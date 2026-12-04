# Task Board

A full-stack task manager separated into frontend, backend, and database components and containerized with Docker Compose.

## Architecture

| Component | Location | Technology | Responsibility |
| --- | --- | --- | --- |
| Frontend | `frontend/` | Nginx, HTML, CSS, vanilla JavaScript | Serves the UI and proxies `/api` calls to the backend |
| Backend | `backend/` | Python standard-library HTTP server | JSON REST API, validation, and database access |
| Database | Compose service `db` | PostgreSQL 16 | Durable task storage in a named volume |

In containers, browser requests flow as `frontend:80 -> backend:8000 -> db:5432`. The frontend proxy means the browser only talks to one origin.

Without Docker, the backend uses SQLite and also serves the static files directly, so the app still runs with only Python installed.

## Run with Docker (recommended)

Requires Docker Engine and the Compose plugin.

```bash
docker compose up --build
```

Open <http://localhost:8000>. Press `Ctrl+C` to stop the foreground process, or run `docker compose down` in another terminal.

Tasks survive restarts because PostgreSQL data is stored in the `pgdata` named volume. To remove the containers **and** reset the data:

```bash
docker compose down -v
```

Useful checks:

```bash
docker compose ps
curl http://localhost:8000/api/health
# {"status": "ok"}
```

Create a `.env` file in the project root to override the default PostgreSQL credentials:

```dotenv
POSTGRES_DB=taskboard
POSTGRES_USER=taskboard
POSTGRES_PASSWORD=taskboard
```

## Run locally without Docker

Requires Python 3.10 or newer. SQLite is used when `DATABASE_URL` is unset.

```bash
cd backend
python3 server.py
```

Open <http://127.0.0.1:8000> (or <http://localhost:8000>).

Example with a different port and database file:

```bash
cd backend
PORT=9000 DB_PATH=/tmp/my-tasks.db python3 server.py
```

To keep it running after closing the terminal:

```bash
cd backend
nohup python3 server.py > server.log 2>&1 &
```

## Configuration

| Variable | Default | Used by | Purpose |
| --- | --- | --- | --- |
| `DATABASE_URL` | unset | Backend | When set, use PostgreSQL instead of SQLite; Compose sets this automatically |
| `DB_PATH` | `backend/data/tasks.db` | Backend | SQLite file location when `DATABASE_URL` is unset |
| `HOST` | `127.0.0.1` | Backend | Interface to bind; Compose uses `0.0.0.0` |
| `PORT` | `8000` | Backend | API listen port |
| `POSTGRES_DB` | `taskboard` | Compose | Database name |
| `POSTGRES_USER` | `taskboard` | Compose | Database user |
| `POSTGRES_PASSWORD` | `taskboard` | Compose | Database password |

## Project layout

```text
.
├── .github/workflows/ci-cd.yml  # CI checks + self-hosted runner deployment
├── docker-compose.yml           # frontend + backend + db services
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt         # PostgreSQL driver
│   ├── database.py              # SQLite/PostgreSQL data layer
│   └── server.py                # JSON API
├── frontend/
│   ├── Dockerfile
│   ├── nginx.conf               # static files + /api proxy
│   └── static/                  # index.html, styles.css, app.js
└── tests/
    └── smoke_test.py            # dependency-free API smoke test
```

## CI/CD with GitHub Actions

The workflow is defined in `.github/workflows/ci-cd.yml`.

**CI** runs on every push and pull request to `main`:

- Python syntax checks
- `tests/smoke_test.py` against a temporary SQLite database
- `docker compose config --quiet`
- `docker compose build`

**CD** runs after CI passes, only on pushes or manual `Run workflow` dispatches from `main`, and only when the repository variable `ENABLE_DEPLOY` is `true`. It runs on a **self-hosted runner on your machine**: it checks out the repo, builds the images, restarts the containers, and checks `/api/health`. No VPS or SSH secrets are needed.

### Configure deployment

1. Add a self-hosted runner in GitHub:
   - Go to **Settings → Actions → Runners → New self-hosted runner**.
   - Select **macOS** and your architecture, then copy and run the shown commands in Terminal.
   - After `config`, install it as a service so it stays online:

     ```bash
     ./svc.sh install
     ./svc.sh start
     ```

   - The runner should appear as **Idle** in GitHub, and its terminal should show `Listening for Jobs`.

2. Go to **Settings → Secrets and variables → Actions → Variables** and set:

   | Variable | Value | Purpose |
   | --- | --- | --- |
   | `ENABLE_DEPLOY` | `true` | Enables the deploy job; until then it is skipped |

3. Keep **Docker Desktop** running on the runner machine and make sure port `8000` is free. If you started the app manually, stop it first:

   ```bash
   docker compose down
   ```

The old SSH secrets (`DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_SSH_KEY`, `DEPLOY_PATH`, `DEPLOY_PORT`) are no longer used and can be deleted.

Security note: self-hosted runners on public repositories can execute code from forks. This workflow only deploys on pushes and manual runs from `main`; keep the runner on a trusted machine.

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

The frontend calls these same endpoints, so changes are persisted in SQLite locally or PostgreSQL in Docker.

## If localhost does not load

**With Docker:** confirm `docker compose ps` shows all three services running and the frontend publishing port `8000`. Then check `curl http://localhost:8000/api/health`.

**Without Docker:** the page is only reachable while `python3 server.py` is running from `backend/`. If the browser shows "Connection refused":

1. Start the server and keep that terminal open.
2. Check the listener: `lsof -nP -iTCP:8000 -sTCP:LISTEN`. Empty output means it is not running.
3. Try <http://127.0.0.1:8000> instead of `localhost`; some systems resolve `localhost` to IPv6 (`::1`) while the local server binds IPv4.
4. If port 8000 is busy, use `PORT=8001 python3 server.py` and open <http://127.0.0.1:8001>.
