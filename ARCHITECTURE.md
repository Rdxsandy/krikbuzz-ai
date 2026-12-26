# Architecture

## System

~~~text
React match center
  | HTTP: auth, match data, predictions, chat, questions
  | WebSocket: ordered deliveries and fan events
  v
FastAPI instance(s)
  |                     |
  | SQLAlchemy async    | Redis Pub/Sub and shared rate limits
  v                     v
MySQL locally           Redis when configured
SQLite for tests        PostgreSQL via DATABASE_URL
~~~

The API owns authentication, scoring, prediction locks and moderation. The browser renders server-provided scores and keeps the last received sequence for reconnects. Local development uses MySQL with an in-process event bus. SQLite remains available for isolated tests and as a backup source.

Production configuration requires PostgreSQL through `DATABASE_BACKEND=url`, a shared Redis URL and a strong JWT secret. `GET /api/health` reports process liveness. `GET /api/ready` checks PostgreSQL and Redis before an instance receives traffic.

## Deliveries and scoring

The simulator or an admin submits a delivery. The service locks the match row in MySQL or PostgreSQL, allocates the next sequence, inserts the delivery, computes a scorecard and settles any completed over in the same transaction. A process-local lock serializes match writes in SQLite. A unique constraint on match and sequence protects the delivery log.

Wides and no-balls add extras without advancing the legal-ball count. Byes and leg-byes advance the count. The scorecard tracks batting and bowling figures separately. Each delivery stores its scorecard snapshot so replay shows the score at that point.

The demo completes the second innings before starting a new cycle after a configurable pause (`SIMULATOR_BREAK_SECONDS`, default 15s). The simulator sleeps `SIMULATOR_INTERVAL_SECONDS` (default 6s) *after* each tick completes so remote database latency never compresses delivery spacing, and renews the Redis leader lock during breaks. The new cycle opens with a 0/0 score and no deliveries, allowing first-over predictions before bowling resumes. Sequence numbers continue increasing across cycles. Predictions and summaries include the cycle so earlier rounds remain distinct. The cycles endpoint reconstructs results from stored scorecard snapshots.

The simulator tracks both batting ends, dismissals and the next player in the batting order. Runs taken rotate the strike, and a completed over swaps the ends. The automatic wide or no-ball penalty does not rotate the strike. A run-out can dismiss either batter. Bowlers stay assigned throughout an over and cannot bowl consecutive overs or exceed their legal-ball quota. Five primary bowlers share the T20 overs, with backups available for manual injections and older logs.

Admin deliveries can omit player names to use the current lineup. Supplied names must match the batting ends and an eligible bowler. Existing deliveries are preserved, and the simulator adopts their recorded pairs where possible. Older cycles are not recalculated.

## Reconnect and replay

1. Register a bounded event queue before reading the delivery log.
2. Read balls with \`seq > since\` in ascending order and send their stored snapshots.
3. Consume queued events. Discard duplicate balls and fetch missing sequences if events arrive out of order.
4. Send live events to each socket independently. A slow socket can time out without blocking other sockets.
5. Poll the durable log after an idle interval (15s with Redis Pub/Sub active, 3s in local single-process mode) to recover from missed Pub/Sub messages. Close an overflowing socket so it can reconnect and replay. Optional `?token=<jwt>` query parameters are validated when supplied.

The client hydrates recent deliveries in one HTTP batch on first load, deduplicates by sequence, reconnects with exponential backoff and saves recent deliveries locally (plus a production service worker for offline shell/scorecard fallback). Chat history, leaderboard and summaries are refreshed on reconnect. Pub/Sub itself does not retain non-ball events.

## Predictions and chat

Prediction submission and delivery ingestion share the match lock. An over locks as soon as its first delivery is recorded, including a wide. The unique key covers user, match, cycle, innings and over. At the sixth legal delivery, the service awards 10 points for an exact bucket, 3 for an adjacent bucket and 0 otherwise. Predictions for unfinished or unplayed overs become void when the innings ends.

Chat requires a valid user. A sliding window allows five attempts per ten seconds. Redis uses an atomic script for shared limits. A local blocklist runs before optional provider moderation (which falls back to the local blocklist if the provider is transiently unavailable). Rejected messages are not stored or broadcast.

## Grounded assistance

Fact sheets are computed from stored deliveries. Ask the Match can send the question and current fact sheets to a configured provider for interpretation. The provider returns a validated intent and optional player, innings, over or cycle. The server reads historical deliveries for the requested match and renders the answer from computed statistics. It supports comparisons between two cycles or innings and the highest innings score across up to five completed cycles. Explicit cycle requests are checked against the returned plan. Missing history and unsupported questions receive a refusal. Provider failures fall back to a limited local question matcher. The provider never calculates statistics.

Commentary and innings highlights run in background tasks after the delivery is committed and published. When configured, a provider writes one grounded commentary sentence from that ball's structured JSON or three concise highlights from the verified fact sheet. Invalid responses or provider failures use deterministic fallbacks. Background jobs are in-process and can be lost during a restart.

## Scaling and limits

With PostgreSQL and Redis, API instances share the log and fan-out channel. A renewable Redis lease selects a simulator leader. The match row lock and unique sequence constraint protect concurrent writes. Each process handles its own socket queues.

At 100,000 connected fans, socket memory, file descriptors and reconnect traffic need capacity planning. Scale API instances behind a load balancer and measure per-connection resource use. A shared replay cache or Redis Stream can reduce database load during reconnect storms. This implementation reads replay from SQL and polls per socket during idle periods, so those paths need optimization and load testing before that scale. Durable background jobs and a transactional outbox would improve recovery from process or broker failures.

## Deployment checks

Use a strong shared JWT secret, TLS, restricted CORS and managed database credentials. Run Alembic migrations before starting PostgreSQL-backed instances. The root Compose file runs PostgreSQL, Redis and two API instances locally. A separate one-time migration copies an existing MySQL database into a dedicated empty PostgreSQL database and verifies copied row counts.

The isolated verification Compose file starts PostgreSQL, Redis and two API instances without using the local MySQL database. The load script spreads 50 WebSocket clients across both instances, checks live delivery within one second, then reconnects 10 clients and checks ordered replay of three missed deliveries. This verifies local two-instance fan-out and replay. It does not measure production capacity or validate TLS, a load balancer, or managed hosting.
