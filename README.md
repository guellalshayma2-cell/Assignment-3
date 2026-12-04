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

Open <http://localhost:8000> in a browser. Press `Ctrl+C` in the terminal to stop the server.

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
