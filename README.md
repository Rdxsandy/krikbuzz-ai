# Krikbuzz Live

A mobile-first cricket match center with a simulated live match, ball-by-ball updates, scorecards, over predictions, fan chat and questions grounded in match data.

The implementation follows the supplied *Krikbuzz Live — Scalable Architecture & Modular Code Guide*. See [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) for the task sequence and [ARCHITECTURE.md](ARCHITECTURE.md) for the system design.

## Live deployment

- **Frontend (Vercel):** [https://krikbuzz-ai-tau.vercel.app](https://krikbuzz-ai-tau.vercel.app)
- **Backend API (Render):** [https://krikbuzz-api-r06q.onrender.com](https://krikbuzz-api-r06q.onrender.com) (`GET /api/ready`)
- **Database & Redis:** Neon PostgreSQL + Upstash Redis (`rediss://`)

> Note on incognito / cold start: The Render backend runs on the free tier (`plan: free` in `render.yaml`) and sleeps after inactivity. The first request after an idle period can take ~30–60 seconds to wake up; the React client displays a reconnecting banner with cached state (if previously loaded) and automatically connects once `/api/matches/demo` and `/ws` become reachable.

## Architecture diagram

![Krikbuzz Live — Scalable System Architecture](docs/architecture-diagram.png)

See [ARCHITECTURE.md](ARCHITECTURE.md) for the replay algorithm, data guarantees, and 100k concurrent fan scaling notes.

## Project layout

- `backend/` contains the FastAPI application, Alembic migrations, migration scripts and pytest suite.
- `frontend/` contains the React 18, Vite, Tailwind CSS, PWA and voice-enabled match center.
- `docs/` contains the architecture diagram embedded above.
- [.env.example](.env.example) lists the shared local configuration keys.
- [.env.production.example](.env.production.example) lists the production configuration keys (secrets live in the hosting provider, never in git).

## Setup

Use Python 3.11 or newer, Node.js 20 or newer, and either a local MySQL 8 server, Docker Desktop (PostgreSQL + Redis), or SQLite for quick local runs.

### 1. Create local `.env` from `.env.example`

From the repository root, copy the example configuration (`.env` is gitignored):

~~~powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
~~~

Set `JWT_SECRET_KEY` in `.env` to a long random value (32+ characters). In `APP_ENV=development`, an unset or placeholder secret generates a temporary key on startup, which invalidates existing sessions after a restart; outside development, a strong secret is strictly enforced.

### 2. Run the backend

#### Option A: Local MySQL 8 (default in `.env.example`)

Set `DATABASE_BACKEND=mysql` and `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD` and `MYSQL_DATABASE` in `.env`.

~~~powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
mysql -u root -p -e "CREATE DATABASE IF NOT EXISTS krikbuzz CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
.\.venv\Scripts\alembic upgrade head
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
~~~

#### Option B: Zero-setup local SQLite

Set `DATABASE_BACKEND=url` and `DATABASE_URL=sqlite+aiosqlite:///./krikbuzz.db` in `.env` (tables are auto-created on startup when using SQLite), then run:

~~~powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
~~~

#### Option C: Docker Compose (PostgreSQL 16 + Redis 7 + 2 API nodes + Frontend)

The root [docker-compose.yml](docker-compose.yml) runs PostgreSQL, Redis, Alembic migrations, two API instances (host ports `8000` and `8001`) and the frontend (`5173`):

~~~powershell
docker compose up --build
~~~

### 3. Run the frontend

In a second terminal, from the repository root:

~~~powershell
Set-Location frontend
npm install
npm run dev
~~~

Open [http://localhost:5173](http://localhost:5173). API documentation is available at [http://localhost:8000/docs](http://localhost:8000/docs). The demo match is seeded at startup and the simulator emits a delivery every 6 seconds by default with a 15-second pause at innings breaks and cycle resets (`SIMULATOR_INTERVAL_SECONDS=6`, `SIMULATOR_BREAK_SECONDS=15`, or `SIMULATOR_ENABLED=false` to pause).

### Database migrations & production deployment (PostgreSQL + Redis)

- **SQLite to MySQL:** Stop the API and run `.\.venv\Scripts\python -m scripts.migrate_sqlite_to_mysql` from `backend/`.
- **MySQL to PostgreSQL:** Stop the API, set `POSTGRES_MIGRATION_URL` to an empty PostgreSQL database, and run `.\.venv\Scripts\python -m scripts.migrate_mysql_to_postgres` from `backend/`. Both migration scripts verify copied row counts and refuse to overwrite populated target databases.
- **Production:** Use the keys in [.env.production.example](.env.production.example) in your hosting secret manager: `APP_ENV=production`, `DATABASE_BACKEND=url`, `DATABASE_URL=postgresql+asyncpg://...`, `REDIS_URL=rediss://...`, a 32+ char `JWT_SECRET_KEY`, and `CORS_ORIGINS`. Set `VITE_API_BASE_URL` and `VITE_WS_BASE_URL` (`wss://...`) at frontend build time. Run `alembic upgrade head` before starting instances and configure `/api/ready` as the health check.

### AI provider settings

- **Default (`LLM_PROVIDER=none`, `ASK_MATCH_PROVIDER=`):** Works without external API keys. Commentary and innings highlights use deterministic templates, chat moderation uses the local regex blocklist, and Ask the Match uses the local structured matcher.
- **Ask the Match only:** Set `ASK_MATCH_PROVIDER=gemini` (or `groq`) with `GEMINI_API_KEY` (or `GROQ_API_KEY`) in `.env`. The provider returns a validated JSON query plan; the server verifies scope and computes/renders the answer exclusively from database statistics.
- **Full AI features:** Set `LLM_PROVIDER=gemini` (or `groq`) with the matching key to also enable LLM-assisted chat moderation (with local regex pre-check and fallback) and vivid ball commentary / 3-highlight innings summaries (with deterministic fallbacks on error or timeout).

## Environment configuration (`.env.example`)

All configuration is loaded from the root `.env` by both `backend/app/config.py` and `frontend/vite.config.js` (`envDir: '..'`). Never commit `.env`; only [.env.example](.env.example) and [.env.production.example](.env.production.example) are tracked.

| Variable(s) | Purpose |
| --- | --- |
| `APP_ENV`, `INSTANCE_ID`, `CORS_ORIGINS` | Runtime mode (`development` / `production`), node identifier for Redis leader lock, allowed frontend origins |
| `DATABASE_BACKEND`, `DATABASE_URL` | `mysql` or `url` (`sqlite+aiosqlite:///...` locally; `postgresql+asyncpg://...` in production) |
| `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE` | Local MySQL 8 connection settings when `DATABASE_BACKEND=mysql` |
| `POSTGRES_MIGRATION_URL` | Target PostgreSQL URL for `scripts.migrate_mysql_to_postgres` |
| `REDIS_URL` | Optional locally; required in production (`redis://` or TLS `rediss://`) for Pub/Sub, rate limits, cache, and simulator lock |
| `JWT_SECRET_KEY`, `JWT_EXPIRE_MINUTES` | HS256 JWT signing secret (32+ chars outside dev) and token TTL (default `1440` min) |
| `ADMIN_SEED_EMAIL`, `ADMIN_SEED_PASSWORD` | Optional startup admin seed credentials (must provide both or neither) |
| `DEMO_MATCH_ID`, `SIMULATOR_ENABLED`, `SIMULATOR_INTERVAL_SECONDS`, `SIMULATOR_BREAK_SECONDS` | Demo match ID (`demo`), automatic ball simulator toggle, delivery cadence (`6`s) and innings/cycle break (`15`s) |
| `LLM_PROVIDER`, `ASK_MATCH_PROVIDER`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `GROQ_API_KEY`, `GROQ_MODEL`, `AI_TIMEOUT_SECONDS` | LLM provider selection (`none`, `gemini`, `groq`), API keys, model names (`gemini-2.5-flash`, `llama-3.3-70b-versatile`) and timeout (`8`s) |
| `VITE_API_BASE_URL`, `VITE_WS_BASE_URL`, `VITE_DEMO_MATCH_ID` | Public frontend build/runtime API, WebSocket (`ws://` or `wss://`), and default match ID |

## Test logins

- **Fan account (Live Deployment & Local — Self-Service Signup):**
  Public registration (`POST /api/auth/signup`, or **Sign in → New here? Create an account** in the UI) is open and always assigns `role: "fan"` (client-supplied `role` values are ignored server-side). Passwords must be 8–72 bytes.
  ~~~powershell
  # Example: create and sign in as a fan on the live API or http://localhost:8000
  Invoke-RestMethod -Method Post -Uri "https://krikbuzz-api-r06q.onrender.com/api/auth/signup" `
    -ContentType "application/json" `
    -Body '{"email":"fan-tester@example.com","password":"fan-password-123","name":"Fan Tester"}'
  ~~~
  If that email already exists (`409`), sign in at `POST /api/auth/login` with `{"email":"fan-tester@example.com","password":"fan-password-123"}`.
- **Admin account (Simulator & Cycle Rollover Endpoints):**
  Admin accounts cannot be created via public signup; they are seeded at startup only when `ADMIN_SEED_EMAIL` and `ADMIN_SEED_PASSWORD` are configured (`backend/app/services/seed.py`). Production admin credentials are stored exclusively in Render secret environment variables and are not committed to this repository.
  - **Local development (`.env`):** Set your own `ADMIN_SEED_EMAIL` and `ADMIN_SEED_PASSWORD` before first startup.
  - **Isolated Docker verification stack (`docker-compose.verify.yml`):** `load-test-admin@localhost` / `load-test-only`
  - **Automated pytest contract suite (`backend/tests/conftest.py`):** `admin@example.com` / `test-admin-password`

## Feature status

| Module / Feature | Status | Details |
| --- | --- | --- |
| **M1: Authentication & RBAC** | Implemented & tested | `POST /api/auth/signup`, `POST /api/auth/login`, `GET /api/auth/me`; bcrypt (12 rounds), HS256 JWT Bearer tokens, server-enforced `fan` and `admin` roles |
| **M2: Live Match Feed, Cricket Engine & Simulator** | Implemented & tested | Pure-function `scorecard()` handling legal vs illegal deliveries (`wide`/`noball` vs `bye`/`legbye`), strike rotation, 11-player batting order & 5-bowler quota (`playing_xi.py`), monotonic `seq` with DB unique constraint, continuous `demo` cycles & manual admin `/simulate` |
| **M3: Real-Time WebSocket Hub & Reconnect Replay** | Implemented & tested | `WS /ws?matchId=...&since=...` (optional `&token=...`); Subscribe-Buffer-Replay-Flush protocol (`ws_manager.py`), bounded client queues (`maxsize=256`) with `1013` resync on overflow, idle DB safety poll, client `localStorage` persistence + exponential backoff + 30-ball HTTP hydration |
| **M4: Over-by-Over Predictions & Leaderboard** | Implemented & tested | Buckets `0-5`, `6-10`, `11+`; server-side over-start lock (`409`), composite unique DB key (`409`), auto-settlement on 6th legal ball (10 pts exact, 3 pts adjacent, 0 otherwise), voiding unfinished overs on innings end, live `leaderboard_update` WS push |
| **M5: Fan Chat, Rate Limiting & AI Moderation** | Implemented & tested | Authenticated chat with Redis Lua sliding-window rate limiter (5 msgs / 10s → `429`, in-memory fallback locally) and two-tier moderation (regex pre-check + optional Gemini/Groq JSON check → `422`) |
| **M6: Grounded AI Commentary & Ask the Match** | Implemented & tested | Non-blocking async ball commentary (`commentary_update` WS event with deterministic fallback); `POST /api/matches/:id/ask` computes a DB `fact_sheet`, extracts a validated JSON `AnswerPlan` (`local_plan` fallback), enforces scope checks, renders from DB stats only, and refuses out-of-scope questions |
| **M7: Mobile-First UI, Over Breakdown & Tests** | Implemented & tested | Responsive React 18 + Vite + Tailwind CSS UI (`Live feed`, `Scorecard`, `Overs` breakdown, `Leaderboard`, `Over prediction`, `Fan chat`, `Ask the match`), ARIA live regions, 29 backend pytest tests, 2 frontend tests, Docker + Render + Vercel configs |
| **G1: Multi-Instance Redis Pub/Sub, Cache & Leader Lock** | Implemented & tested | Redis `PSUBSCRIBE match:*:events`, distributed NX/EX + Lua simulator leader lock, fail-open match/leaderboard Redis caching, 2-instance 50-client WS load benchmark (`docker-compose.verify.yml` + `tests/load_test_ws.py`) |
| **G2: AI 3-Highlight Innings Summary** | Implemented & tested | Async `write_summary` on innings end (`innings_summaries` table, `innings_summary` WS event, `GET /api/matches/:id/summaries`), deterministic fallback when unconfigured or on error |
| **Bonus: Offline PWA Scorecard** | Implemented | `frontend/public/manifest.json`, `icon.svg`, and `sw.js` (Network-First, Cache-Fallback for app shell and `/api/matches`) registered in production builds plus `localStorage` fallback |
| **Bonus: Voice "Ask the Match"** | Implemented | Browser Web Speech API (`SpeechRecognition \|\| webkitSpeechRecognition`) via `frontend/src/hooks/useVoiceInput.js` in the Ask panel |
| **Bonus: Web Push Wicket Alerts** | Not implemented (optional) | `POST /api/push/subscribe`, VAPID keys, and `pywebpush` wicket notifications were left out of scope |

## API quick reference

All required endpoint paths, WebSocket message types, prediction buckets, and Ask-the-Match intents match the specification contract:

| Endpoint | Auth | Purpose |
| --- | --- | --- |
| `GET /api/health` | Public | Process liveness check (`{"status": "ok"}`) |
| `GET /api/ready` | Public | PostgreSQL + Redis readiness check (`{"status": "ready"}` or `503`) |
| `POST /api/auth/signup` | Public | Register a `fan` user and return `{token, user}` |
| `POST /api/auth/login` | Public | Authenticate and return `{token, user}` |
| `GET /api/auth/me` | Bearer | Validate token and return current user profile |
| `GET /api/matches` | Public | List matches with current scorecards (includes `demo`) |
| `GET /api/matches/{match_id}` | Public | Read a single match frame and current scorecard |
| `GET /api/matches/{match_id}/balls?since=0` | Public | Read deliveries with `seq > since` in ascending order |
| `GET /api/matches/{match_id}/overs?cycle=1&innings=1` | Public | Read over-by-over totals and deliveries for an innings |
| `GET /api/matches/{match_id}/cycles?limit=10` | Public | Read recent cycle scorecards and results |
| `POST /api/matches/{match_id}/simulate` | Admin | Inject a simulated or custom delivery (`201`; `403` for `fan`) |
| `POST /api/matches/{match_id}/cycles/next` | Admin | Start the next demo cycle after completion (`409` if live) |
| `POST /api/matches/{match_id}/predictions` | Bearer | Submit an over prediction (`"0-5"`, `"6-10"`, `"11+"`; `409` if locked/duplicate) |
| `GET /api/matches/{match_id}/predictions/me` | Bearer | Read the signed-in user's predictions for the cycle |
| `GET /api/matches/{match_id}/leaderboard` | Public | Read the current cycle's standings |
| `POST /api/matches/{match_id}/chat` | Bearer | Post a fan chat message (5/10s rate limit → `429`; moderation → `422`) |
| `GET /api/matches/{match_id}/chat?limit=50` | Public | Read recent chat messages in chronological order |
| `POST /api/matches/{match_id}/ask` | Public | Ask a grounded question about current or historical match cycles |
| `GET /api/matches/{match_id}/summaries` | Public | Read generated 3-highlight innings summaries for the current cycle |
| `WS /ws?matchId=demo&since=0` | Optional `&token=<jwt>` | Stream ordered live events and lossless reconnect replay |

- **WebSocket event `type` values:** `ball`, `commentary_update`, `chat`, `leaderboard_update`, `innings_summary`, `match_state` (plus `resync` close code `1013` on slow-client queue overflow).
- **Prediction over indexing:** API over numbers are 0-based (`over: 0` is the first over in the UI).
- **Supported Ask the Match questions:** Current/historical cycle or innings scores, run rates, targets, top scorers/wicket-takers, specific player batting/bowling figures, over summaries, extras breakdowns, recent balls, cycle winners, 2-cycle/2-innings comparisons, and highest score across the last 1–5 completed cycles. Unanswerable questions return `"I cannot answer that from the current match data."`.

## Verification

### Backend unit & contract tests (29 tests)

Uses an isolated in-memory SQLite database (`backend/tests/conftest.py`):

~~~powershell
Set-Location backend
.\.venv\Scripts\python -m pytest
~~~

### Frontend unit tests & production build

~~~powershell
Set-Location frontend
npm test
npm run build
~~~

### Two-instance PostgreSQL + Redis WebSocket benchmark

Uses [docker-compose.verify.yml](docker-compose.verify.yml) on localhost ports `18000` and `18001` with its own volume and `SIMULATOR_ENABLED=false` (does not touch your local MySQL database):

~~~powershell
docker compose -p krikbuzz-verify -f docker-compose.verify.yml up --build -d
Invoke-RestMethod http://localhost:18000/api/ready
Invoke-RestMethod http://localhost:18001/api/ready
Set-Location backend
$env:ADMIN_SEED_EMAIL = "load-test-admin@localhost"
$env:ADMIN_SEED_PASSWORD = "load-test-only"
.\.venv\Scripts\python tests/load_test_ws.py --base http://localhost:18000 --ws-bases ws://localhost:18000,ws://localhost:18001
docker compose -p krikbuzz-verify -f docker-compose.verify.yml down -v
~~~

The benchmark connects 50 WebSocket clients evenly across both API nodes, emits a delivery, asserts all 50 receive the exact `seq` within `< 1000ms`, then disconnects 10 clients, emits 3 deliveries, reconnects with their prior `since`, and verifies ordered replay of all 3 missed balls.

## AI usage log

### 1. Development-time AI usage

| Phase | How AI was used | Human / automated verification |
| --- | --- | --- |
| Architecture & spec blueprint | Used the 19-page *Krikbuzz Live — Scalable Architecture & Modular Code Guide* and [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) to define schemas, endpoints, WebSocket replay rules and grounded Q&A guardrails. | Checked every table, endpoint, error code (`401`/`403`/`409`/`422`/`429`) and WS frame against `backend/app/api.py` and `backend/tests/test_contract.py`. |
| Backend & frontend implementation (`2026-12-21` to `2026-12-26`) | AI coding assistance was used to draft and iterate on FastAPI services, Alembic migrations, React UI components, PWA/voice hooks, and test files across commits `d844edb`–`0fa8507`. | Verified scoring edge cases (`wide`/`noball`/`bye`/`legbye`/run-out), cycle rollovers, historical Q&A scope checks, Redis caching/lock release, and UI build via 29 backend `pytest` tests, 2 `node --test` checks, and `vite build`. |
| Documentation & pre-submission audit (`2026-12-27`) | Used Antigravity (Gemini) to audit git history for secrets, verify live Render/Vercel endpoints, confirm test suites pass, and document test logins, `.env.example`, feature status, and this AI usage log in `README.md`. | Ran `pytest`, `npm test`, `npm run build`, git history secret scan, GitHub API visibility check, and live endpoint probes directly against the workspace and live deployment. |

### 2. Runtime AI usage (in-app LLM integrations)

All runtime LLM calls are centralized in `backend/app/services/ai_service.py` and `backend/app/services/match_qa.py` (`gemini-2.5-flash` via Gemini REST API or `llama-3.3-70b-versatile` via Groq REST API, `AI_TIMEOUT_SECONDS=8`). **AI never blocks ball ingestion and never computes statistics:**

| Feature / Function | Trigger & Provider Flag | Input & Output Contract | Deterministic Fallback & Guardrail |
| --- | --- | --- | --- |
| Ball commentary (`write_commentary`) | Async background task after DB commit & WS publish (`LLM_PROVIDER`) | Single ball JSON → ≤ 25-word sentence (max 220 chars) | Never delays live `ball` broadcast; falls back to `fallback_commentary()` templates |
| Chat moderation (`moderate`) | `POST /api/matches/{id}/chat` (`LLM_PROVIDER`) | Message JSON → strict JSON `{"allowed": bool, "reason": str}` | Local regex `ABUSE_PATTERN` runs first (`422`); transient provider failure falls back to local blocklist |
| Ask the Match (`answer_match`) | `POST /api/matches/{id}/ask` (`ASK_MATCH_PROVIDER` or `LLM_PROVIDER`) | Question + server-computed `fact_sheet` → strict Pydantic `AnswerPlan` JSON | LLM text never reaches users; `check_requested_scope` validates cycles, `answer_history_plan` renders solely from DB stats, `local_plan` regex fallback on error/timeout, and unsupported queries return `"I cannot answer that from the current match data."` |
| Innings summary (`write_summary`) | Async background task on innings end (`LLM_PROVIDER`) | Verified innings `fact_sheet` → JSON `{"highlights": [3 strings]}` | Persisted to `innings_summaries` and broadcast via `innings_summary`; falls back to 3 deterministic stat bullets |
