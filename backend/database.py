"""Database access layer for the Task Board.

Local runs use SQLite. Containerized runs set DATABASE_URL and use PostgreSQL.
All SQL lives here so the HTTP layer stays independent of the database engine.
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parent
DEFAULT_DB_PATH = ROOT / "data" / "tasks.db"
VALID_STATUSES = ("todo", "in_progress", "done")
UPDATABLE_FIELDS = frozenset({"title", "description", "status"})


class DatabaseError(Exception):
    """Raised when the configured database cannot satisfy a request."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _as_dict(cursor: Any, row: Any) -> dict:
    columns = [description[0] for description in cursor.description]
    return dict(zip(columns, row))


class Database:
    """Persistence for tasks, backed by SQLite or PostgreSQL."""

    def __init__(self) -> None:
        self.url = os.environ.get("DATABASE_URL", "").strip()
        self.kind = "postgres" if self.url else "sqlite"
        self.path = Path(os.environ.get("DB_PATH", DEFAULT_DB_PATH))

    @staticmethod
    def _sql(sql: str, placeholder: str) -> str:
        return sql.replace("?", placeholder) if placeholder != "?" else sql

    @contextmanager
    def _connection(self) -> Iterator[tuple[Any, str]]:
        placeholder = "%s" if self.kind == "postgres" else "?"

        if self.kind == "postgres":
            try:
                import psycopg
            except ImportError as exc:
                raise DatabaseError("psycopg is required when DATABASE_URL is set") from exc
            try:
                conn = psycopg.connect(self.url)
            except Exception as exc:
                raise DatabaseError(f"Could not connect to PostgreSQL: {exc}") from exc
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            try:
                conn = sqlite3.connect(self.path)
            except sqlite3.Error as exc:
                raise DatabaseError(f"Could not open SQLite database: {exc}") from exc
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")

        try:
            yield conn, placeholder
            conn.commit()
        except Exception as exc:
            conn.rollback()
            if isinstance(exc, DatabaseError):
                raise
            raise DatabaseError(str(exc)) from exc
        finally:
            conn.close()

    def _execute(self, conn: Any, sql: str, placeholder: str, params: tuple = ()) -> Any:
        try:
            return conn.execute(self._sql(sql, placeholder), params)
        except Exception as exc:
            raise DatabaseError(str(exc)) from exc

    def initialize(self) -> None:
        """Create the schema and seed example tasks on first run."""
        if self.kind == "postgres":
            schema = """
                CREATE TABLE IF NOT EXISTS tasks (
                    id SERIAL PRIMARY KEY,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'todo'
                        CHECK (status IN ('todo', 'in_progress', 'done')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """
        else:
            schema = """
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'todo'
                        CHECK (status IN ('todo', 'in_progress', 'done')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """

        with self._connection() as (conn, placeholder):
            self._execute(conn, schema, placeholder)
            count = self._execute(conn, "SELECT COUNT(*) FROM tasks", placeholder).fetchone()[0]
            if count == 0:
                now = utc_now()
                seed_rows = (
                    ("Explore the app", "Add, edit, filter and complete tasks from the board.", "todo", now, now),
                    ("Check the API", "Every action goes through the local JSON API.", "in_progress", now, now),
                    ("Inspect the database", "Tasks are persisted in SQLite locally and PostgreSQL in Docker.", "done", now, now),
                )
                insert = "INSERT INTO tasks (title, description, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?)"
                for row in seed_rows:
                    self._execute(conn, insert, placeholder, row)

    def list_tasks(self, status: str = "all") -> list[dict]:
        if status != "all" and status not in VALID_STATUSES:
            raise DatabaseError("Invalid status filter")

        with self._connection() as (conn, placeholder):
            if status == "all":
                cursor = self._execute(
                    conn,
                    "SELECT * FROM tasks ORDER BY created_at DESC, id DESC",
                    placeholder,
                )
            else:
                cursor = self._execute(
                    conn,
                    "SELECT * FROM tasks WHERE status = ? ORDER BY created_at DESC, id DESC",
                    placeholder,
                    (status,),
                )
            return [_as_dict(cursor, row) for row in cursor.fetchall()]

    def create_task(self, title: str, description: str, status: str) -> dict:
        now = utc_now()
        insert = "INSERT INTO tasks (title, description, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?)"
        if self.kind == "postgres":
            insert += " RETURNING id"

        with self._connection() as (conn, placeholder):
            cursor = self._execute(conn, insert, placeholder, (title, description, status, now, now))
            task_id = cursor.fetchone()[0] if self.kind == "postgres" else cursor.lastrowid
            cursor = self._execute(conn, "SELECT * FROM tasks WHERE id = ?", placeholder, (task_id,))
            return _as_dict(cursor, cursor.fetchone())

    def update_task(self, task_id: int, updates: dict) -> dict | None:
        if not updates:
            return None
        if not set(updates).issubset(UPDATABLE_FIELDS):
            raise DatabaseError("Unsupported field to update")

        fields = list(updates)
        assignments = ", ".join(f"{field} = ?" for field in fields)
        sql = f"UPDATE tasks SET {assignments}, updated_at = ? WHERE id = ?"
        params = (*(updates[field] for field in fields), utc_now(), task_id)

        with self._connection() as (conn, placeholder):
            cursor = self._execute(conn, sql, placeholder, params)
            if cursor.rowcount == 0:
                return None
            cursor = self._execute(conn, "SELECT * FROM tasks WHERE id = ?", placeholder, (task_id,))
            return _as_dict(cursor, cursor.fetchone())

    def delete_task(self, task_id: int) -> bool:
        with self._connection() as (conn, placeholder):
            cursor = self._execute(conn, "DELETE FROM tasks WHERE id = ?", placeholder, (task_id,))
            return cursor.rowcount > 0

    def stats(self) -> dict:
        with self._connection() as (conn, placeholder):
            cursor = self._execute(
                conn,
                "SELECT status, COUNT(*) AS count FROM tasks GROUP BY status",
                placeholder,
            )
            rows = cursor.fetchall()

        counts = {status: 0 for status in VALID_STATUSES}
        for row in rows:
            if row[0] in counts:
                counts[row[0]] = row[1]
        return {"total": sum(counts.values()), **counts}


db = Database()
