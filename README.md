# Krikbuzz Live

A mobile-first cricket match center with a simulated live match, ball-by-ball updates, scorecards, over predictions, fan chat and questions grounded in match data.

The implementation follows the supplied *Krikbuzz Live — Scalable Architecture & Modular Code Guide*. See [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) for the task sequence and [ARCHITECTURE.md](ARCHITECTURE.md) for the design.

## Project layout

- `backend/` contains the FastAPI application, database migrations and tests.
- `frontend/` contains the React, Vite and Tailwind match center.
- `.env.example` lists the shared configuration values.

## Local setup

Use Python 3.11 or newer and Node.js 20 or newer. SQLite is the default and needs no separate database server.

From the repository root, copy the example configuration.

~~~powershell
Copy-Item .env.example .env
~~~

Set `JWT_SECRET_KEY` in `.env` to a long random value. The development default generates a temporary key on startup, which invalidates existing sessions after a restart.

To enable the admin-only simulator endpoint and load benchmark, set both `ADMIN_SEED_EMAIL` and `ADMIN_SEED_PASSWORD` before the first API startup. The seed creates an admin only when the email is unused. Public signup always creates a fan.

Create the Python environment and install dependencies.

~~~powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
~~~

SQLite tables and the demo match are created at startup. The default database file is `krikbuzz.db` in the repository root. API documentation is available at [http://localhost:8000/docs](http://localhost:8000/docs).

In a second terminal, from the repository root, start the frontend.

~~~powershell
Set-Location frontend
npm install
npm run dev
~~~

Open [http://localhost:5173](http://localhost:5173). The simulator emits a delivery every three seconds by default. Set `SIMULATOR_ENABLED=false` in `.env` to stop automatic deliveries.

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
| `POST /api/matches/demo/ask` | Ask a question about the current innings |

Connect to `ws://localhost:8000/ws?matchId=demo&since=0` for live events and replay. Prediction over numbers start at zero, so `over: 0` means the first over.

## Verification

Run the unit and API tests from `backend/`. The test configuration uses an isolated in-memory SQLite database.

~~~powershell
.\.venv\Scripts\python -m pytest
~~~

For the 50-client benchmark, start the API with the simulator disabled and an admin seed configured. Export the same admin credentials into the benchmark terminal before running the script.

~~~powershell
$env:ADMIN_SEED_EMAIL = "your-admin-email"
$env:ADMIN_SEED_PASSWORD = "your-admin-password"
.\.venv\Scripts\python tests/load_test_ws.py
~~~

From `frontend/`, run `npm run build` to check the production bundle. The benchmark measures a local run and is not a production capacity guarantee.

## PostgreSQL and Redis

For the guide's multi-instance configuration, set `DATABASE_URL` to a `postgresql+asyncpg://` URL and `REDIS_URL` to the shared Redis URL. Use the same strong JWT secret on every API instance. Run migrations from `backend/` before starting the API.

~~~powershell
.\.venv\Scripts\alembic upgrade head
~~~

The root `docker-compose.yml` also defines a development environment with PostgreSQL, Redis, a migration service, two API instances and the frontend. Start it with `docker compose up --build` after setting the secret and optional admin credentials in `.env`. The API instances listen on host ports 8000 and 8001. The included database password and Compose defaults are for local development only.

## AI settings

The default `LLM_PROVIDER=none` works without API keys. Commentary and highlights use deterministic templates, and Ask the Match answers a limited set of recognized questions from computed statistics. Local chat moderation uses a small blocklist.

To enable provider-assisted moderation and selection of verified commentary and highlights, set `LLM_PROVIDER` to `gemini` or `groq` and supply the corresponding API key. Chat text is sent to the configured provider for moderation. Provider errors block chat submission until moderation is available. Commentary and summaries fall back to local wording.

## Current scope

The match center starts on the demo match. SQLite is intended for one local API process. Redis enables cross-instance event delivery and shared chat limits. Push notifications, installable offline PWA support and voice input remain bonus tasks after core verification. The browser stores the last scorecard and recent deliveries for offline viewing.
