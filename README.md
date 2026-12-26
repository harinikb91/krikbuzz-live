# Krikbuzz Live

An original mobile-first cricket match centre for an always-running **simulated** T20 game. Built with Python FastAPI, vanilla HTML/CSS/JavaScript, SQLite, raw WebSockets, JWT and an optional OpenAI-compatible LLM provider.

> Candidate learning project generated with AI assistance. Review, understand, modify and test every feature yourself. Do not claim that AI assistance was absent. The competition requires a fresh public repo and authentic development history. This ZIP is an updated local copy; it does not mean this revision has been deployed or submitted.

**Start here:** [SUBMISSION_GUIDE.md](SUBMISSION_GUIDE.md) has the deadline-day action plan, hosting steps and walkthrough practice.

## 1. Run locally (Windows PowerShell)

1. Extract the ZIP and open the `krikbuzz-live` folder in VS Code. Install Python 3.12 or later.
2. Open the terminal and run:

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. The simulator runs independently of browser tabs. The Swagger API documentation is at **http://127.0.0.1:8000/docs**. No Node or Maven installation is necessary.

Use the built-in demo fan account:
- Email: `fan@example.test`
- Password: `DemoFan123!`
- Role: fan (not an administrator)
- To get your own prediction history, sign up with a different email.

To test admin access, stop server using Ctrl+C, configure `ADMIN_EMAIL`, `ADMIN_PASSWORD` (strong unique password, minimum 8 chars), then restart. A seeded account is created once; changing the environment variable after creation does not change that account's password. Do not publish an admin password. For separate local-only test admin credentials use a fresh local DB. Never delete production storage for a credential change.

Linux/macOS: use `python3 -m venv .venv`, `.venv/bin/python`, `cp .env.example .env`, and the same uvicorn arguments.

## 2. Enable actual AI features

The default no-key run is usable, but **does not meet the full AI requirement**. Configure the server only, in `.env`:
- `LLM_URL`: a provider's full OpenAI-compatible chat-completions endpoint. The example is Gemini's OpenAI-compatible endpoint.
- `LLM_MODEL`: a currently enabled model for your provider/account; the example is a configurable identifier, not a guarantee of availability.
- `LLM_API_KEY`: your provider key. Never place it in frontend JavaScript, Git or screenshots.
- Restart. The dashboard badge distinguishes configuration, active AI commentary and unavailable/fallback mode; /api/config also exposes process-level success/failure counts without revealing credentials. Check commentary entries marked AI commentary, test a grounded question and test chat moderation.

How AI is grounded:
- Each ball immediately publishes the score and either factual fallback or cached AI-selected commentary. On a cache miss, a background Gemini call chooses one of three validated lines using only the delivery outcome facts (runs, legality and wicket). A valid selection is persisted and sent as a commentary update. Future identical outcomes reuse it, labelled Cached AI commentary. Only nine outcome types exist. This is constrained AI selection and reuse, not fresh model-generated prose on every ball.
- Ask classifies a question into a supported match-data intent. The server renders all statistics from the stored snapshot. If a model request is unavailable, basic supported questions use deterministic fallback; unsupported requests refuse. The API and UI distinguish model-assisted classification from fallback.
- Chat: local abuse filter plus LLM binary classification for non-obvious messages. With a configured key the server fails closed (503) on unavailable/invalid moderation. Flagged messages get 422. Without a key, the limited local filter is only a demo, not comprehensive moderation.
- The old per-ball approach could attempt 34,560 model calls/day. The updated app shares rolling limits across commentary, chat and Q&A: AI_RPM=12 and AI_RPD=450 (conservative defaults for the observed 15 RPM/500 RPD project limits). Only one provider request is in flight; busy or over-budget requests are skipped rather than queued. HTTP 429 triggers exponential cooldown starting at two minutes, honoring a longer Retry-After. Successful selections, usage timestamps and cooldown are persisted in SQLite. The app cannot account for other clients using the same Google project or restore an already-exhausted provider quota. Stop unused local simulator processes.

## 3. What to try

1. Open two tabs and see matching sequences advance automatically.
2. Sign up in different tabs, submit a next-over bucket; one prediction per fan per over. Duplicate/locked predictions return 409. Correct prediction earns 10 points, adjacent 3.
3. Open leaderboard after the over. The actual total and points appear in prediction history.
4. Test reconnect on the dashboard. Wait 8–10 seconds then reconnect; missed sequence events catch the client up.
5. Send chat from one tab; the other sees it. A 6th attempt within 10 s returns 429. Abuse returns 422.
6. Ask “Who is the top scorer?”, “What is the current score?”, “What is the required run rate?” and an unrelated question.
7. Test admin and fan simulate calls. The admin can generate a delivery; fan is rejected.
8. Restart with persistent SQLite storage: accounts, scores, deliveries, predictions, chat, cache and quota state survive. If free hosting erases storage, the client reloads on a history-reset notification; erased data cannot be recovered.

## 4. API contract

All URLs relative to your host. Auth uses `Authorization: Bearer <token>`. Swagger docs are available.

| Method | Path | Request / notes |
|---|---|---|
| GET | /api/health | {"status":"ok"} |
| POST | /api/auth/signup | email, password, name; returns token and user |
| POST | /api/auth/login | email, password; returns token and user |
| GET | /api/matches | {"matches":[...]} with match id demo |
| GET | /api/matches/demo/balls?since=0 | {"balls":[...]} ascending by seq |
| WS | /ws?matchId=demo&since=0 | raw JSON ball events, then live events; commentary/chat/leaderboard/replay_complete event types |
| POST | /api/matches/demo/predictions | innings, over, bucket (0-5, 6-10, 11+); fan only |
| GET | /api/matches/demo/predictions | own history, fan or admin token |
| GET | /api/matches/demo/leaderboard | leaderboard |
| POST | /api/matches/demo/chat | text; token required |
| GET | /api/matches/demo/chat | recent 50 messages |
| POST | /api/matches/demo/ask | question; returns answer and answerSource |
| POST | /api/matches/demo/simulate | admin only |
| GET | /api/config | AI config, interval, safe metrics, limits and backoff status |

Innings IDs keep increasing across the endless demo (1,2,3,4…), overs are **1-based**; snapshots expose the exact open `predictionInnings` and `nextOver`. If the current over already started, predict the following over. A wide/no-ball locks the current over even though not legal. Incomplete played final overs settle using runs actually scored; unplayed future overs are void. Match pairs simulate first innings and chase, then a new match starts with the same stable demo id, and monotonic sequence continues.

## 5. Testing

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Contract tests launch a temporary server and database. They check authentication/roles, duplicate predictions and locking, chat moderation and rate limits, score calculation, replay and 50 simultaneous independent WebSocket clients. Engine tests use deterministic outcomes and mock AI selection. Quota regression tests check HTTP 429 cooldown, cache reuse, both rolling budgets and grounded Q&A fallback. HEAD and stale reconnect cursor tests are also included; no API credits spent.
Local measurements do not prove the public live site meets the one-second requirement. Run load tests against the deployed host with permission; watch p95/worst fan-out, timeouts, lost/duplicate sequences and CPU/memory. Browser UI still requires manual verification on real phones/desktop; this environment lacked a working Chromium executable.

## 6. Deployment

Use a host capable of **always-on** HTTP/WebSockets and persistent volumes. Deploy as **one worker/one replica**, because the simulator and hub are process-local. The included Dockerfile runs uvicorn on the host-provided PORT (default 8000). Mount persistent disk at /data; `DB_PATH=/data/krikbuzz.sqlite3`. Configure JWT_SECRET with a random 32-byte value, admin credentials, LLM credentials, `BALL_INTERVAL=2.5`, and other env values in the host's secret manager.
 
For example, a container host can build the Dockerfile from your GitHub repository and assign an HTTPS domain. Do not assume free plans run continuously or provide persistent disks: verify their current terms, costs and wake/sleep behavior first. A frontend-only static host by itself cannot run this backend. Serve the client and API from the same public HTTPS domain to simplify WebSocket and CORS behavior. Ensure no reverse proxy buffers/upgrades incorrectly and WS uses wss://. Confirm health endpoint and incognito access from another network and keep it online until January 31, 2027.

To run Docker locally if installed:
```bash
docker build -t krikbuzz-live .
docker run --rm -p 8000:8000 --env-file .env -e DB_PATH=/data/krikbuzz.sqlite3 -v krikbuzz-data:/data krikbuzz-live
```

### Current Render deployment limitations

Existing deployed URL: https://krikbuzz-live-82qv.onrender.com. Candidate screenshots showed successful deployment, healthy API, incognito access and connected live scoring. They also showed Gemini HTTP 429 and no successful AI calls in that deployed process. The updated revision in this ZIP must still be deployed and tested.

Render Free can sleep with inactivity and has no persistent disk. Cold starts delay requests; the simulator stops while suspended, and instance replacement can erase SQLite data (scores, accounts, chat, predictions, AI cache and quota state). The client can recover from a stale reconnect cursor but cannot recover deleted data. This is a demo hosting compromise, not full always-live or persistent-storage compliance. Actual always-on compute and a persistent disk are needed for that requirement. Avoid artificial keep-alive traffic.

Diagnostics at /api/config: success counts successful provider responses, failure counts unsuccessful calls, cacheHits counts reused model selections, rateLimited counts observed 429 responses, skipped counts deferred calls, and aiLimits.backoffSeconds shows the cooldown remaining. A configured key alone does not prove successful Gemini operation.

## 7. Feature status (honest)

| Requirement | Status |
|---|---|
| M1 authentication and roles | Implemented; local contract tests |
| M2 persistent score and sequence | Implemented; local consistency tests |
| M3 fan-out and ordered replay | Implemented; 50 client local test, not verified on public deployment |
| M4 over predictions + leaderboard | Implemented; duplicate/locking and deterministic point calculation tests |
| M5 chat + rate limit | Implemented; local and mock-provider tests. Configured AI moderation fails closed with 503 during quota outages; live AI moderation still needs verification. |
| M6 commentary, grounded answers | Constrained LLM selection, cache, quota handling, fallback and mocked guardrail tests. New revision actual live provider calls remain unverified. |
| M7 mobile responsiveness & UX | Responsive frontend, source labels and error states; candidate screenshots verified previous desktop/incognito view. Updated mobile/desktop testing remains pending. |
| G1 Redis multi-instance | Not implemented |
| G2 AI summary | Not implemented |
| Bonus features | Not implemented |

## 8. Git and submission

For first-time setup only, create a **new public repository** after the allowed unlock time, with truthful development commits. Harini already has https://github.com/harinikb91/krikbuzz-live. Preserve the existing .git, .env, .venv and data directories when updating; inspect the diff, run tests, commit and push to main. Do not reinitialize Git. Do not fabricate commit dates. Review, test and commit your own genuine improvements before the deadline. Run `git status` and check that `.env`, local storage and credentials are ignored. Use GitHub's new repository interface, then:

```bash
git init
git add .
git commit -m "Set up match centre and backend"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPO.git
git push -u origin main
```

Do not run those commands using literal placeholders. Use your own GitHub URL. Make subsequent commits for your genuine changes/tests/docs. The submission form links lock. Only submit after real deployment, testing, personal review and meeting the declaration honestly.

## 9. AI usage log (initial assistance)

- 21 Dec 2026: ChatGPT assisted with architecture, generated initial Python backend, HTML/CSS/JS frontend, tests, docs and Dockerfile from supplied brief.
- AI assistance is not evidence of independent authorship. Candidate must add own review, changes, test findings, model-provider setup, deployment and reasoning to this log.
- 26 Dec 2026: ChatGPT reviewed the existing ZIP, added bounded AI background work and metrics, HTTP security headers, reconnect and chat-race refinements, model HTTP mock tests, realtime chat tests, and a submission-day guide. No live deployment or actual external model call was performed.
- 26 Dec 2026: ChatGPT reviewed the uploaded project ZIP and revised source for outcome caching, shared AI limits, 429 cooldown, honest source labels, basic Q&A fallback and stale cursor recovery; added regression tests and updated docs. Tests use a mock or disabled provider. Candidate must personally review and verify the live revision.
- Add each later AI tool, purpose, code affected, changes you made, and how you verified them.

## 10. Proposed 3-line description (edit to match your real deployed features)

Krikbuzz Live is a simulated T20 match centre with live scores, ordered WebSocket replay, over predictions, leaderboards and fan chat.
Built using FastAPI, SQLite, WebSockets, JWT and constrained Gemini integration with cached selections and quota-aware fallback.
Live AI verification is pending; next I would add always-on persistent hosting and scalable Redis-based fan-out.

Only revise this description to claim working live AI after actually verifying successful provider calls.
