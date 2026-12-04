"""SQLite storage for the Task Board application."""

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_DB_PATH = ROOT / "data" / "tasks.db"
VALID_STATUSES = ("todo", "in_progress", "done")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    """Open a connection, creating the data directory when needed."""
    db_path = Path(path or os.environ.get("DB_PATH", DEFAULT_DB_PATH))
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialize(path: str | Path | None = None) -> None:
    """Create the schema and seed a few example tasks on first run."""
    conn = connect(path)
    try:
        with conn:
            conn.execute(
                """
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
            )
            count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
            if count == 0:
                now = utc_now()
                conn.executemany(
                    """
                    INSERT INTO tasks (title, description, status, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            "Explore the app",
                            "Add, edit, filter and complete tasks from the board.",
                            "todo",
                            now,
                            now,
                        ),
                        (
                            "Check the API",
                            "Every action goes through the local JSON API.",
                            "in_progress",
                            now,
                            now,
                        ),
                        (
                            "Inspect the database",
                            "Tasks are persisted in data/tasks.db with SQLite.",
                            "done",
                            now,
                            now,
                        ),
                    ],
                )
    finally:
        conn.close()
