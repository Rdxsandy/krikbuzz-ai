# Krikbuzz Live

A mobile-first cricket match center with a simulated live match, ball-by-ball updates, scorecards, over predictions, fan chat and questions grounded in match data.

The implementation follows the supplied *Krikbuzz Live — Scalable Architecture & Modular Code Guide*. See [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) for the task sequence and [ARCHITECTURE.md](ARCHITECTURE.md) for the design.

## Project layout

- `backend/` contains the FastAPI application, database migrations and tests.
- `frontend/` contains the React, Vite and Tailwind match center.
- `.env.example` lists the shared configuration values.

## Live deployment

- **Frontend (Vercel):** [https://krikbuzz-ai-tau.vercel.app](https://krikbuzz-ai-tau.vercel.app)
- **Backend API (Render):** [https://krikbuzz-api-r06q.onrender.com](https://krikbuzz-api-r06q.onrender.com) (`GET /api/ready`)
- **Database & Redis:** Neon PostgreSQL + Upstash Redis (`rediss://`)

## Local setup

Use Python 3.11 or newer, Node.js 20 or newer and a local MySQL 8 server.

From the repository root, copy the example configuration.

~~~powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
~~~

Set `JWT_SECRET_KEY` in `.env` to a long random value. The development default generates a temporary key on startup, which invalidates existing sessions after a restart.

Set `DATABASE_BACKEND=mysql` and the `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD` and `MYSQL_DATABASE` values in `.env`. Keep the password in the local file. The default database name is `krikbuzz`. Use a dedicated database account for shared deployments.

To enable the admin-only simulator endpoint and load benchmark, set both `ADMIN_SEED_EMAIL` and `ADMIN_SEED_PASSWORD` before the first API startup. The seed creates an admin only when the email is unused. Public signup always creates a fan.

Create the Python environment and install dependencies.

~~~powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
mysql -u root -p -e "CREATE DATABASE IF NOT EXISTS krikbuzz CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
.\.venv\Scripts\alembic upgrade head
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
~~~

The demo match is seeded at startup. API documentation is available at [http://localhost:8000/docs](http://localhost:8000/docs).

To move an existing SQLite database into an empty MySQL database, stop the API and run `.\.venv\Scripts\python -m scripts.migrate_sqlite_to_mysql` from `backend/`. The script creates the database if needed, applies migrations, copies records and verifies row counts. It refuses to overwrite target data. The SQLite source remains unchanged. Skip this step if the data has already been migrated.

In a second terminal, from the repository root, start the frontend.

~~~powershell
Set-Location frontend
npm install
npm run dev
~~~

Open [http://localhost:5173](http://localhost:5173). The simulator emits a delivery every six seconds by default with a 15-second pause at innings breaks and cycle resets. Tune `SIMULATOR_INTERVAL_SECONDS` and `SIMULATOR_BREAK_SECONDS` in `.env`, or set `SIMULATOR_ENABLED=false` to stop automatic deliveries.

## API quick reference

| Endpoint | Purpose |
| --- | --- |
| `GET /api/health` | Check that the API is running |
| `GET /api/matches` | List matches and their current scorecards |
| `GET /api/matches/demo/balls?since=0` | Read deliveries after a sequence number |
| `GET /api/matches/demo/overs?cycle=1&innings=1` | Read over totals and deliveries for an innings |
| `GET /api/matches/demo/cycles?limit=10` | Read recent cycle scorecards and results |
| `POST /api/matches/demo/cycles/next` | Start a new cycle after completion, as an admin |
| `POST /api/auth/signup` | Register a fan |
| `POST /api/auth/login` | Get a bearer token |
| `POST /api/matches/demo/predictions` | Submit an authenticated over prediction |
| `GET /api/matches/demo/leaderboard` | Read the current cycle's standings |
| `GET /api/matches/demo/chat` | Read recent chat messages |
| `POST /api/matches/demo/ask` | Ask about the current match or its saved cycles |

Connect to `ws://localhost:8000/ws?matchId=demo&since=0` for live events and replay. Prediction over numbers start at zero, so `over: 0` means the first over.

## Verification

Run the unit and API tests from `backend/`. The test configuration uses an isolated in-memory SQLite database.

~~~powershell
.\.venv\Scripts\python -m pytest
~~~

For a repeatable benchmark, use the isolated two-instance PostgreSQL and Redis stack. It binds only to localhost, uses its own database volume, and keeps the simulator disabled. It does not touch the local MySQL match database.

~~~powershell
docker compose -p krikbuzz-verify -f docker-compose.verify.yml up --build -d
~~~

Wait for both APIs to return healthy.

~~~powershell
Invoke-RestMethod http://localhost:18000/api/health
Invoke-RestMethod http://localhost:18001/api/health
~~~

From `backend/`, run the load test with the local verification admin. It spreads 50 WebSocket clients across both API instances, sends a delivery through the first instance, and checks that all clients receive it within one second. It then reconnects 10 clients across both instances and checks that they replay the three missed deliveries in order.

~~~powershell
$env:ADMIN_SEED_EMAIL = "load-test-admin@localhost"
$env:ADMIN_SEED_PASSWORD = "load-test-only"
.\.venv\Scripts\python tests/load_test_ws.py --base http://localhost:18000 --ws-bases ws://localhost:18000,ws://localhost:18001
~~~

The script adds four deliveries to the dedicated verification database on each run. Remove the stack and its isolated database volume when finished.

~~~powershell
docker compose -p krikbuzz-verify -f docker-compose.verify.yml down -v
~~~

From `frontend/`, run `npm run build` to check the production bundle. A successful local benchmark is a development check, not a production capacity guarantee.
## PostgreSQL and Redis

For production, use the variables listed in [.env.production.example](.env.production.example) as the field names for your hosting provider's secret settings. Set `APP_ENV=production`, `DATABASE_BACKEND=url`, a PostgreSQL `DATABASE_URL` using `postgresql+asyncpg://`, a shared `REDIS_URL`, a strong shared `JWT_SECRET_KEY`, and the public frontend origin in `CORS_ORIGINS`. Use the provider's TLS-enabled Redis URL. Keep credentials in the provider's secret manager and URL-encode reserved characters in database passwords.

~~~powershell
.\.venv\Scripts\alembic upgrade head
~~~

The API exposes `GET /api/health` for process health and `GET /api/ready` for PostgreSQL and Redis readiness. The deployment platform should use `/api/ready` for instance health checks.

The root `docker-compose.yml` defines a local PostgreSQL and Redis environment with a migration service, two API instances and the frontend. Start it with `docker compose up --build`. The API instances listen on host ports 8000 and 8001. Its database password and JWT fallback are for local development only.

To preserve existing MySQL match history, stop the local API, set `POSTGRES_MIGRATION_URL` to a dedicated empty PostgreSQL database, and run the one-time copy from `backend/`.

~~~powershell
.\.venv\Scripts\python -m scripts.migrate_mysql_to_postgres
~~~

The migration applies Alembic, copies all application rows, verifies the counts and resets PostgreSQL ID sequences. It refuses to overwrite existing target data. Keep the MySQL source unchanged until the PostgreSQL deployment has been confirmed.

For hosted deployment, the API and all instances need the same PostgreSQL URL and Redis URL. Set `VITE_API_BASE_URL` and `VITE_WS_BASE_URL` at frontend build time. The WebSocket URL must use `wss://` on HTTPS sites. Run Alembic migrations as a release step before starting or scaling API instances.

## AI settings

The default `LLM_PROVIDER=none` works without API keys. Commentary and highlights use deterministic templates. Ask the Match can answer a limited set of recognized questions locally. Local chat moderation uses a small blocklist.

To enable Ask the Match independently, set `ASK_MATCH_PROVIDER=gemini` and `GEMINI_API_KEY` in the root `.env`. The provider receives the question and computed match facts, then selects a structured query. The server renders the answer from stored statistics. Unsupported questions receive a refusal. Provider errors or timeouts fall back to the local question matcher.

Restart the backend after changing `.env`. Ask the Match sends a request to the configured provider for each question while enabled.

Questions can refer to a cycle or innings, such as “Who won the previous cycle?”, “How many runs did Sharma score in cycle 1?” or “Compare scores in cycles 1 and 2”. The highest-score query supports the last one to five completed cycles. Historical figures come from this demo match's saved deliveries. Questions about future results, other matches or missing history receive a refusal.

To enable provider-assisted moderation, vivid single-sentence commentary and 3-highlight innings summaries, set `LLM_PROVIDER` to `gemini` or `groq` and supply the corresponding API key. Chat text is sent to the configured provider for moderation (falling back to the local blocklist if the provider is unavailable). Commentary and summaries fall back to deterministic wording on error.

## Current scope

The match center starts on the demo match. PostgreSQL (`DATABASE_BACKEND=url`) and MySQL are supported alongside SQLite for isolated tests. Redis enables cross-instance event delivery and shared chat limits. Offline PWA caching (`manifest.json` + `sw.js`) and Voice "Ask the Match" are included. Web Push wicket alerts remain optional and require VAPID keys and a subscriptions migration.
