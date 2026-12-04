"""Dependency-free smoke test for the Task Board API.

Starts the backend with a temporary SQLite database, exercises the REST API,
then shuts the server down. Used by CI and runnable locally with:

    python3 tests/smoke_test.py
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "backend" / "server.py"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_for_health(base_url: str, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/api/health", timeout=1) as response:
                if response.status == 200:
                    return
        except Exception as exc:  # noqa: BLE001 - retry until the server is ready
            last_error = exc
            time.sleep(0.2)
    raise RuntimeError(f"Backend did not become healthy: {last_error}")


def call(base_url: str, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        f"{base_url}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as exc:
        return exc.code, json.load(exc)


def run_checks(base_url: str) -> None:
    status, health = call(base_url, "GET", "/api/health")
    assert status == 200 and health == {"status": "ok"}, health

    status, created = call(
        base_url,
        "POST",
        "/api/tasks",
        {"title": "CI smoke test", "description": "temporary", "status": "todo"},
    )
    assert status == 201, (status, created)
    task_id = created["task"]["id"]

    status, tasks = call(base_url, "GET", "/api/tasks?status=todo")
    assert status == 200 and any(task["id"] == task_id for task in tasks["tasks"])

    status, updated = call(base_url, "PATCH", f"/api/tasks/{task_id}", {"status": "done"})
    assert status == 200 and updated["task"]["status"] == "done"

    status, stats = call(base_url, "GET", "/api/stats")
    assert status == 200 and stats["done"] >= 1

    status, deleted = call(base_url, "DELETE", f"/api/tasks/{task_id}")
    assert status == 200 and deleted["deleted"] == task_id

    status, error = call(base_url, "GET", "/api/tasks?status=invalid")
    assert status == 400 and "error" in error

    with urllib.request.urlopen(f"{base_url}/") as response:
        assert response.status == 200 and b"Task Board" in response.read()


def main() -> None:
    port = free_port()
    base_url = f"http://127.0.0.1:{port}"

    with tempfile.TemporaryDirectory() as temp_dir:
        env = os.environ.copy()
        env["PORT"] = str(port)
        env["DB_PATH"] = str(Path(temp_dir) / "tasks.db")
        env.pop("DATABASE_URL", None)

        process = subprocess.Popen(
            [sys.executable, str(SERVER)],
            cwd=ROOT,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            wait_for_health(base_url)
            run_checks(base_url)
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

    print("PASS: health, CRUD, stats, validation and static UI")


if __name__ == "__main__":
    main()
