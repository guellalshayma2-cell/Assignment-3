"""Task Board JSON API.

Run locally with: python3 server.py
In Docker the backend container starts it with HOST=0.0.0.0 and DATABASE_URL set.
"""

from __future__ import annotations

import json
import mimetypes
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import database

ROOT = Path(__file__).resolve().parent
STATIC_CANDIDATES = (ROOT / "static", ROOT.parent / "frontend" / "static")
STATIC_DIR = next((path for path in STATIC_CANDIDATES if path.is_dir()), STATIC_CANDIDATES[-1])
TASK_ID_PATTERN = re.compile(r"^/api/tasks/(\d+)$")


class TaskBoardHandler(BaseHTTPRequestHandler):
    server_version = "TaskBoard/2.0"

    # ---------- response helpers ----------

    def send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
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
            self.send_json(404, {"error": "File not found"})
            return
        content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # ---------- routing ----------

    def do_OPTIONS(self) -> None:
        self.send_json(204, {})

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            if path in ("/", "/index.html"):
                index = STATIC_DIR / "index.html"
                if index.is_file():
                    self.serve_file(index)
                else:
                    self.send_json(404, {"error": "Frontend is served by the frontend container"})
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
        except database.DatabaseError as exc:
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

            task = database.db.create_task(title, description, status)
            self.send_json(201, {"task": task})
        except ValueError as exc:
            self.send_json(400, {"error": str(exc)})
        except database.DatabaseError as exc:
            self.send_json(500, {"error": f"Database error: {exc}"})

    def do_PATCH(self) -> None:
        match = TASK_ID_PATTERN.match(urlparse(self.path).path)
        if not match:
            self.send_json(404, {"error": "Endpoint not found"})
            return
        task_id = int(match.group(1))

        try:
            data = self.read_json()
            updates: dict[str, str] = {}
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

            task = database.db.update_task(task_id, updates)
            if task is None:
                self.send_json(404, {"error": "Task not found"})
                return
            self.send_json(200, {"task": task})
        except ValueError as exc:
            self.send_json(400, {"error": str(exc)})
        except database.DatabaseError as exc:
            self.send_json(500, {"error": f"Database error: {exc}"})

    def do_DELETE(self) -> None:
        match = TASK_ID_PATTERN.match(urlparse(self.path).path)
        if not match:
            self.send_json(404, {"error": "Endpoint not found"})
            return
        task_id = int(match.group(1))
        try:
            if not database.db.delete_task(task_id):
                self.send_json(404, {"error": "Task not found"})
                return
            self.send_json(200, {"deleted": task_id})
        except database.DatabaseError as exc:
            self.send_json(500, {"error": f"Database error: {exc}"})

    # ---------- API implementations ----------

    def serve_static(self, path: str) -> None:
        relative = path[len("/static/") :]
        if not relative:
            self.send_json(404, {"error": "File not found"})
            return
        root = STATIC_DIR.resolve()
        candidate = (STATIC_DIR / relative).resolve()
        if candidate != root and root not in candidate.parents:
            self.send_json(403, {"error": "Forbidden"})
            return
        if not candidate.is_file():
            self.send_json(404, {"error": "File not found"})
            return
        self.serve_file(candidate)

    def list_tasks(self, query: dict) -> None:
        status = query.get("status", ["all"])[0]
        if status != "all" and status not in database.VALID_STATUSES:
            self.send_json(400, {"error": "Invalid status filter"})
            return
        tasks = database.db.list_tasks(status)
        self.send_json(200, {"tasks": tasks})

    def task_stats(self) -> None:
        self.send_json(200, database.db.stats())


def main() -> None:
    database.db.initialize()
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer((host, port), TaskBoardHandler)
    print(f"Task Board API is running at http://{host}:{port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Task Board API...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
