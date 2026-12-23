# Krikbuzz Live development plan

The source is the 19-page *Krikbuzz Live — Scalable Architecture & Modular Code Guide*. Tasks follow its modules, with related pages grouped together. Local development uses MySQL. SQLite is used for isolated tests. PostgreSQL and Redis are optional deployment paths.

## Tasks

| Task | Guide pages | Deliverable | Verification after dependencies are installed |
| --- | --- | --- | --- |
| 1. Project foundation | 1–7 | Configuration, database models, local MySQL, dependency manifests | Start the API and confirm tables and the demo match exist |
| 2. Authentication | 8–9 | Signup, login, JWT and server-side roles | Check duplicate email, invalid credentials and admin access |
| 3. Cricket engine and simulator | 10–12 | Legal-ball scoring, immutable sequence, demo simulator | Run scoring unit tests and inspect over rollover |
| 4. Live delivery | 12–13 | WebSocket replay, buffering, local fan-out and optional Redis | Run the 50-client script and reconnect ten clients |
| 5. Predictions | 13–14 | Over locks, unique predictions, points and leaderboard | Check locked and duplicate submissions and scoring |
| 6. Fan chat | 14–15 | Authentication, sliding window and moderation | Check 429 and 422 responses and chat delivery |
| 7. Grounded assistance | 15–16 | Deterministic fact sheet, answers, asynchronous commentary and innings highlights | Check supported questions, refusal and provider fallback |
| 8. Web interface | 17–18 | Responsive match center, connection recovery, chat, predictions and questions | Check keyboard access, narrow screens and offline recovery |
| 9. Verification and scale | 18–19 | Contract tests, load script and architecture notes | Run tests, then exercise two PostgreSQL/Redis API instances |

## Order of work

1. Review the code and install the dependencies in the README.
2. Run unit and API tests with the simulator disabled.
3. Start the local services and check the match center in a browser.
4. Run the WebSocket benchmark against the local API.
5. Configure PostgreSQL and Redis and verify cross-instance delivery before deployment.

Push notifications, an installable offline PWA and voice input are bonus tasks. The guide places them after the core tests pass. They remain for that phase.
