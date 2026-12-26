# Krikbuzz architecture and trade-offs

## System diagram

```mermaid
flowchart TD
    A[Browser mobile-first match centre] -->|REST and JWT| B[FastAPI single worker]
    A <-->|Raw WebSocket JSON| H[Ordered broadcast hub]
    S[Simulator every 2.5 s] --> T[Atomic delivery transaction]
    B --> D[(SQLite WAL, persistent disk)]
    T --> D
    T -->|Commit then publish| H
    T -->|Cache miss| L[LLM commentary selector]
    D -->|Cached selection| T
    L --> Q[Shared AI request budget and cooldown]
    B --> M[Chat moderation and intent classifier]
    M --> Q
    Q --> G[Gemini API]
    L -->|Validated update| D
    L --> H
    M -->|Finite classifications| B
```

## Data model

- `users`: integer PK, unique normalized email, name, salted PBKDF2-HMAC-SHA256 password hash, server-managed role.
- `matches`: PK id, JSON state (seq, innings, legal balls, runs, wickets, batters, target, current-over stats).
- `balls`: compound PK (match_id, seq), innings/over, JSON delivery plus the exact post-delivery scoreboard. Sequence is never reset when an innings or demo match loops.
- `predictions`: compound PK (match_id, user_id, innings, over), validated bucket, points and actual_runs. Unique key prevents a double prediction even if two requests arrive concurrently.
- `chat`: id, match/user FK, text, UTC epoch creation time.
- `ai_commentary_cache`: model/endpoint/outcome/options hash and validated choice index.
- `ai_requests`: timestamp per attempted provider call, indexed and pruned.
- `ai_backoff`: persisted cooldown expiry and consecutive 429 streak.
- Derived leaderboard: GROUP BY user and SUM(points), ordered by points then scored prediction count/name.

## Scoring

Legal deliveries increment legalBalls. Wides/no-balls add one extra but no legal delivery. Simplified demo assumes no runs off no-balls, no run-outs on wides, and no complex dismissal types; it does not attempt full professional cricket rules. Wickets increment wickets, odd legal runs swap striker, six legal deliveries end an over and rotate strike. Extras are included in score and over total. Overs are quotient.remainder, never decimal fractions. Run rate = runs * 6 / legal balls. The chase ends when target reached, ten wickets or 120 legal balls. At innings end the next tick begins the next innings/match; unique innings keys remain global.

The in-process asyncio lock serializes simulator, admin simulate and prediction checks. SQLite BEGIN IMMEDIATE transaction commits ball + state + points together before broadcast. Actual played final partial over is settled; a predicted over never played is marked void. A prediction can be accepted only for the exact open innings/over; the first delivery, even illegal, closes it.

## Reconnect design

1. Browser remembers last consumed seq, not timestamp.
2. New socket passes last seq in URL. Under the same lock used for publication, capture current high-water seq and add client queue.
3. Query DB in ascending indexed batches for seq > last and <= captured high water.
4. New balls published after registration accumulate in that client's queue while replay is sent. Drain queue **after** replay. Send a replay_complete informational message even when no deliveries were missed.
5. Browser deduplicates seq <= last and reconnects on a sequence gap. Clients that can't keep up are closed with 1013 and can reconnect from their last sequence. Per-client bounded queue prevents one slow fan from blocking all other fans. HTTP history endpoint also exposes full replay.
6. Database recovery after restart uses persisted state. Short restarts pause the simulator, then resume. There is no backfill of hypothetical balls while process was offline. If storage has been lost and the client cursor exceeds the server sequence, the server emits history_reset; the client clears stale state and reloads.

## AI guardrails

Score calculation never depends on AI. Commit and publish fallback facts immediately. Background LLM receives only specific ball facts and factual commentary choices; output must be a valid choice index. Approved alternative is persisted and sent as commentary event keyed by original seq, not as another ball. The valid selection index is cached by model/endpoint/outcome/options and reused only for identical outcomes (llm-cache). There are nine possible outcomes, with no score or batter names inside cached lines. UI distinguishes fresh selection, cached selection and factual fallback.

Ask: LLM is a classifier, not a statistic generator. Intent maps to deterministic answer function with snapshot from stored data. No model-provided name or number is displayed. Unknown intent refuses. Default offline or quota-limited fallback supports clear basic questions, not conversational history or arbitrary questions. Chat sends text as untrusted data; local abuse checks plus binary model moderation, and fails closed when configured moderation is unavailable.

## What breaks first at 100,000 fans?

- One process would run out of connection/file descriptor/memory capacity, network egress and CPU fan-out budget. Per-client queues and serialized DB work become bottlenecks.
- Scale with independent WS gateway instances, Redis pub/sub (or durable broker), authoritative single simulator/leader election, PostgreSQL with indexed event log, and per-instance replay plus cursor barrier. Redis alone is not durable replay. Use cache for score snapshot, rate limits in shared Redis and health/metrics.
- Backpressure, reconnection storms, and long catch-up require paginated replay, retention/archival policies and client deduplication. The mandated history endpoint currently returns all requested rows and is expensive for very old cursors. SQLite JSON snapshots per delivery trade extra storage for simple reliable replay; disk consumption will grow over months. Benchmark disk and bandwidth before deployment.
- LLM cost/rate limit needs queue metrics and quotas; separate worker pool, circuit breaker and validated fallback so live delivery is never delayed. Never report fallback as LLM output. At most nine outcome-specific cache-fill tasks may be pending. A single provider gate avoids building a queue. Default rolling app-local limits are 12 requests/minute and 450 requests/24 hours across commentary, Q&A and moderation. HTTP 429 causes exponential cooldown honoring Retry-After. Cache, counters and cooldown persist in SQLite while the disk survives. Shared Google project usage outside this app is not tracked. During overload, live scoring and cached/fallback commentary remain available; configured AI moderation fails closed.

## Security and engineering limitations

JWT tokens signed HS256 with expiry, server role looked up in DB, salted password hashes, parameterized SQL, unique DB constraints and client HTML escaping. Production hardening still needed: ingress auth/signup/ask rate limits, per-user/host abuse protection, secure session rotation/revocation, logging/metrics, backups and restore testing. JWT lives in browser sessionStorage; XSS mitigation and CSP are important. In-process chat rate-limit counters reset on restart; scale-out needs shared state. Public demo account is a fan, so anyone can use it; encourage unique signups for evaluation.
 
The implementation is deliberately single-instance, not an assertion of production-scale readiness. Do not use it to serve actual cricket data or gambling.

## Current hosting trade-off

Render Free may sleep, stopping the simulator, and replace ephemeral storage, losing SQLite state including AI cache. The client can recover stale cursors but cannot restore lost data. Always-on compute and persistent storage are needed for full compliance. Public-scale latency and live Gemini operation for this revision remain unverified.
