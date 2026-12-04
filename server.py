"""Local full-stack task board: static frontend + JSON API + SQLite database.

Run with: python3 server.py
Then open: http://localhost:8000
"""

import json
import mimetypes
import os
import re
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import database

ROOT = Path(__file__).resolve().parent
STATIC_DIR = ROOT / "static"
TASK_ID_PATTERN = re.compile(r"^/api/tasks/(\d+)$")


class TaskBoardHandler(BaseHTTPRequestHandler):
    server_version = "TaskBoard/1.0"

    # ---------- response helpers ----------

    def send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length == 0:
            return {}
        try:
            data = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError("Request body must be valid JSON") from exc
        if not isinstance(data, dict):
            raise ValueError("Request body must be a JSON object")
        return data

    def serve_file(self, file_path: Path) -> None:
        try:
            body = file_path.read_bytes()
        except OSError:
            self.send_error(404, "File not found")
            return
        content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # ---------- routing ----------

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            if path in ("/", "/index.html"):
                self.serve_file(STATIC_DIR / "index.html")
            elif path.startswith("/static/"):
                self.serve_static(path)
            elif path == "/api/health":
                self.send_json(200, {"status": "ok"})
            elif path == "/api/tasks":
                self.list_tasks(parse_qs(parsed.query))
            elif path == "/api/stats":
                self.task_stats()
            else:
                self.send_json(404, {"error": "Endpoint not found"})
        except sqlite3.Error as exc:
            self.send_json(500, {"error": f"Database error: {exc}"})

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/api/tasks":
            self.send_json(404, {"error": "Endpoint not found"})
            return
        try:
            data = self.read_json()
            title = str(data.get("title", "")).strip()
            description = str(data.get("description", "")).strip()
            status = str(data.get("status", "todo")).strip()

            if not title or len(title) > 200:
                self.send_json(400, {"error": "Title is required and must be at most 200 characters"})
                return
            if len(description) > 2000:
                self.send_json(400, {"error": "Description must be at most 2000 characters"})
                return
            if status not in database.VALID_STATUSES:
                self.send_json(400, {"error": "Invalid status"})
                return

            now = database.utc_now()
            with database.connect() as conn:
                cursor = conn.execute(
                    """
                    INSERT INTO tasks (title, description, status, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (title, description, status, now, now),
                )
                row = conn.execute("SELECT * FROM tasks WHERE id = ?", (cursor.lastrowid,)).fetchone()
            self.send_json(201, {"task": dict(row)})
        except ValueError as exc:
            self.send_json(400, {"error": str(exc)})
        except sqlite3.Error as exc:
            self.send_json(500, {"error": f"Database error: {exc}"})

    def do_PATCH(self) -> None:
        match = TASK_ID_PATTERN.match(urlparse(self.path).path)
        if not match:
            self.send_json(404, {"error": "Endpoint not found"})
            return
        task_id = int(match.group(1))

        try:
            data = self.read_json()
            updates = {}
            for field in ("title", "description", "status"):
                if field not in data:
                    continue
                value = str(data[field]).strip()
                if field == "title":
                    if not value or len(value) > 200:
                        self.send_json(400, {"error": "Title is required and must be at most 200 characters"})
                        return
                elif field == "description" and len(value) > 2000:
                    self.send_json(400, {"error": "Description must be at most 2000 characters"})
                    return
                elif field == "status" and value not in database.VALID_STATUSES:
                    self.send_json(400, {"error": "Invalid status"})
                    return
                updates[field] = value

            if not updates:
                self.send_json(400, {"error": "No supported fields to update"})
                return
            updates["updated_at"] = database.utc_now()

            columns = ", ".join(f"{field} = ?" for field in updates)
            with database.connect() as conn:
                cursor = conn.execute(
                    f"UPDATE tasks SET {columns} WHERE id = ?",
                    (*updates.values(), task_id),
                )
                if cursor.rowcount == 0:
                    self.send_json(404, {"error": "Task not found"})
                    return
                row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            self.send_json(200, {"task": dict(row)})
        except ValueError as exc:
            self.send_json(400, {"error": str(exc)})
        except sqlite3.Error as exc:
            self.send_json(500, {"error": f"Database error: {exc}"})

    def do_DELETE(self) -> None:
        match = TASK_ID_PATTERN.match(urlparse(self.path).path)
        if not match:
            self.send_json(404, {"error": "Endpoint not found"})
            return
        task_id = int(match.group(1))
        try:
            with database.connect() as conn:
                cursor = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            if cursor.rowcount == 0:
                self.send_json(404, {"error": "Task not found"})
                return
            self.send_json(200, {"deleted": task_id})
        except sqlite3.Error as exc:
            self.send_json(500, {"error": f"Database error: {exc}"})

    # ---------- API implementations ----------

    def serve_static(self, path: str) -> None:
        relative = path[len("/static/") :]
        if not relative:
            self.send_json(404, {"error": "File not found"})
            return
        candidate = (STATIC_DIR / relative).resolve()
        if candidate != STATIC_DIR.resolve() and STATIC_DIR.resolve() not in candidate.parents:
            self.send_json(403, {"error": "Forbidden"})
            return
        if not candidate.is_file():
            self.send_json(404, {"error": "File not found"})
            return
        self.serve_file(candidate)

    def list_tasks(self, query: dict) -> None:
        status = query.get("status", ["all"])[0]
        with database.connect() as conn:
            if status == "all":
                rows = conn.execute(
                    "SELECT * FROM tasks ORDER BY created_at DESC, id DESC"
                ).fetchall()
            elif status in database.VALID_STATUSES:
                rows = conn.execute(
                    "SELECT * FROM tasks WHERE status = ? ORDER BY created_at DESC, id DESC",
                    (status,),
                ).fetchall()
            else:
                self.send_json(400, {"error": "Invalid status filter"})
                return
        self.send_json(200, {"tasks": [dict(row) for row in rows]})

    def task_stats(self) -> None:
        with database.connect() as conn:
            rows = conn.execute("SELECT status, COUNT(*) AS count FROM tasks GROUP BY status").fetchall()
        counts = {status: 0 for status in database.VALID_STATUSES}
        for row in rows:
            counts[row["status"]] = row["count"]
        self.send_json(200, {"total": sum(counts.values()), **counts})


def main() -> None:
    database.initialize()
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer((host, port), TaskBoardHandler)
    print(f"Task Board is running at http://{host}:{port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Task Board...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
