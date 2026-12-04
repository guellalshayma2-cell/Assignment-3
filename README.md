# Task Board

A small full-stack task manager that runs entirely on a local machine.

- **Frontend:** HTML, CSS and vanilla JavaScript in `static/`
- **Backend:** Python standard-library HTTP server in `server.py` (JSON REST API)
- **Database:** SQLite, stored at `data/tasks.db` and created automatically on first run

No third-party packages are required.

## Run locally

Requires Python 3.10 or newer.

```bash
python3 server.py
```

Open <http://127.0.0.1:8000> (or <http://localhost:8000>) in a browser. Press `Ctrl+C` in the terminal to stop the server.

### Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `HOST` | `127.0.0.1` | Interface to bind. Use `0.0.0.0` to allow other machines on the network. |
| `PORT` | `8000` | Port to listen on. |
| `DB_PATH` | `data/tasks.db` | SQLite database file location. |

Example:

```bash
PORT=9000 DB_PATH=/tmp/my-tasks.db python3 server.py
```

To keep it running after closing the terminal:

```bash
nohup python3 server.py > server.log 2>&1 &
```

### If localhost does not load

The app is only reachable while `python3 server.py` is running. If the browser shows "Connection refused" or a blank page:

1. Start the server and keep that terminal open:

   ```bash
   python3 server.py
   ```

2. Check that something is listening on port 8000:

   ```bash
   lsof -nP -iTCP:8000 -sTCP:LISTEN
   ```

   If the output is empty, the server is not running.

3. Try <http://127.0.0.1:8000> instead of `localhost`. On some systems `localhost` resolves to IPv6 (`::1`) while this server binds IPv4 (`127.0.0.1`).

4. If port 8000 is already in use, pick another port:

   ```bash
   PORT=8001 python3 server.py
   ```

   Then open <http://127.0.0.1:8001>.

5. Confirm the API responds:

   ```bash
   curl http://127.0.0.1:8000/api/health
   ```

   Expected output: `{"status": "ok"}`.

## API

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Health check |
| `GET` | `/api/tasks?status=all` | List tasks; `status` can be `all`, `todo`, `in_progress`, or `done` |
| `POST` | `/api/tasks` | Create a task from `{"title", "description", "status"}` |
| `PATCH` | `/api/tasks/{id}` | Update any of `title`, `description`, `status` |
| `DELETE` | `/api/tasks/{id}` | Delete a task |
| `GET` | `/api/stats` | Task counts by status |

Example:

```bash
curl -X POST http://localhost:8000/api/tasks \
  -H 'Content-Type: application/json' \
  -d '{"title": "Write documentation", "description": "Explain how to run the app", "status": "todo"}'
```

The frontend calls these same endpoints, so changes are persisted in SQLite across restarts.
