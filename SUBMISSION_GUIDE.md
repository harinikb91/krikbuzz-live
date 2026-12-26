# India AI Open Round 2 — Harini's submission checklist

Deadline: **Sunday 27 December 2026, 11:59 PM IST**. Links lock on submission. The live app must remain online through 31 January 2027. Use this package as an AI-assisted starting point; personally review and test the code, record real AI use, and make only honest declarations.

## Step 1 — Run on Windows today

Extract the ZIP. Open the extracted `krikbuzz-live` folder in VS Code. The terminal path must be the folder containing main.py.

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Python 3.12 is recommended. Open http://127.0.0.1:8000 and http://127.0.0.1:8000/docs. Test the public demo fan (fan@example.test / DemoFan123!) and your own fan signup. The scoreboard advances even if your browser is closed, while the process runs. Stop with Ctrl+C. The UI is served by FastAPI, so no frontend dev server or npm install is needed.

## Step 2 — Actual LLM, not just fallback
Create an API key in your own Gemini/other compatible provider account. Google AI Studio keys: https://aistudio.google.com/apikey. Check the currently enabled model and usage limits; use only credentials you're authorized to use. The example endpoint is the OpenAI-compatible chat completions interface. Edit .env locally:
```dotenv
LLM_URL=https://generativelanguage.googleapis.com/v1beta/openai/chat/completions
LLM_MODEL=YOUR_ENABLED_MODEL_ID
LLM_API_KEY=YOUR_REAL_KEY
```
Replace placeholders and restart. Also generate JWT_SECRET via `python -c "import secrets; print(secrets.token_hex(32))"`. Never put real keys/passwords in Git or screenshots. The revised simulator caches AI selections for nine delivery outcomes; all AI features share 12 RPM / 450 requests per rolling 24 hours by default. HTTP 429 triggers cooldown. This does not restore exhausted provider quota; verify successful actual AI calls after quota becomes available. Cached commentary and deterministic fallback are labelled separately. Fallback mode is **not full M5/M6 compliance**. Confirm AI commentary labels and nonzero commentary count in /api/config, ask questions, and test AI moderation. If provider calls fail, fix model/key/quota; do not label deterministic fallback as AI.

## Step 3 — Test thoroughly
Open a second VS Code terminal:
```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
The included test results are local only. The tests do not spend real AI credits. Manually test:
- Two browser tabs: same increasing sequence and score; wides/no-balls do not increment overs.
- Signup, login, invalid credentials, fan cannot simulate, optional private admin can simulate.
- Predict each open over; duplicate blocked; actual results and leaderboard update after the over.
- Test reconnect button; wait 8 seconds; reconnect and see all missed deliveries.
- Chat between tabs; abuse blocked, sixth attempt rate limited, and legitimate messages allowed. Verify actual LLM classification with the key configured.
- Ask top scorer/current score and unsupported historical or future question. Check answer from scorecard.
- Mobile width (DevTools if available), keyboard tab navigation, loading/error states. Check Chrome/Edge incognito.

## Step 4 — GitHub
For first-time setup only, create a fresh **public** repository at https://github.com/new (after 21 Dec 2026 12 AM, as required). Name example `krikbuzz-live`. Do not initialize with an online README if pushing the existing folder.
```powershell
git init
git status
git add .
git diff --cached --name-only
git commit -m "Build and test Krikbuzz live match centre"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/krikbuzz-live.git
git push -u origin main
```
Replace YOUR_USERNAME. Inspect staged files BEFORE committing; exclude .env, data/, .venv/, local databases and any credentials. Make real commits for your own changes and tests; do not fabricate dates/history. Open the repository in an incognito browser. README.md, ARCHITECTURE.md, .env.example, source, Dockerfile and tests must be visible.

### Update the existing GitHub and Render project

Harini already has a GitHub repository and deployed URL. Keep both. Extract this ZIP to a separate directory, copy its contents into the existing checkout without deleting .git, .env, .venv or data, run tests, then inspect changes and commit:

```powershell
git status
git diff --stat
git add main.py static/app.js tests/test_ai_quota.py tests/test_engine.py tests/test_contract.py .env.example README.md ARCHITECTURE.md SUBMISSION_GUIDE.md TEST_RESULTS.txt
git commit -m "Handle Gemini quota limits and improve reconnect recovery"
git push origin main
```

Render should auto-deploy. Retain your real private environment variables; rotate the key previously exposed in screenshots. Keep BALL_INTERVAL=2.5. AI_RPM=12 and AI_RPD=450 are optional defaults. Stop unused local simulator processes. Check /api/config, actual commentary source labels and live Q&A/chat. If quota remains blocked close to the deadline, submit working partial features with honest documentation.

## Step 5 — Deploy an always-on service
This is one Python web service (not Vercel-only static hosting). One possible host is Render: https://dashboard.render.com/. Review actual pricing and resource limits before choosing a plan, and use a persistent disk. Render free web services idle and lose local files, so are unsuitable for the always-live SQLite requirement. Official docs: https://render.com/docs/free and https://render.com/docs/disks.

For first-time setup only, in Render choose a new Web Service, connect the repository, select Docker language (included Dockerfile), and choose an always-on paid instance if affordable. Add a persistent disk mounted at /data and set:
- DB_PATH=/data/krikbuzz.sqlite3
- BALL_INTERVAL=2.5
- JWT_SECRET=<unique generated secret>
- ADMIN_EMAIL=<private admin email>
- ADMIN_PASSWORD=<unique strong password>
- DEMO_FAN_PASSWORD=DemoFan123!
- LLM_URL, LLM_MODEL, LLM_API_KEY as tested earlier.
Set health check /api/health. Keep one replica and one uvicorn worker; the simulator/WS hub is in-process. Render provides PORT; the Dockerfile binds 0.0.0.0. Check logs, wait for successful deployment, then copy the real HTTPS URL. Other always-on Docker hosts with persistent storage also work; verify their terms. Do not start a paid service without checking total costs. Do not use mock AI as a live provider.

## Step 6 — Verify live before submission
Open your actual URL in incognito; check /api/health returns {"status":"ok"}, /api/matches contains demo and that seq advances every <=3 sec. Sign up, predict, chat, ask, disconnect and reconnect; verify mobile display. Restart only when safe; confirm persistent state. Use the public live test script only against your own service:
```powershell
.\.venv\Scripts\python.exe tests/live_smoke.py https://YOUR-LIVE-HOST
```
Record real measured results and update README's feature status and AI usage log. The script tests 50 WebSockets receiving common deliveries, but host/network conditions matter: it is not a guarantee about the evaluator's results.

## Step 7 — Submit the project
Use the actual portal's form from your mail. Enter actual public repo URL, actual working live HTTPS URL, and an accurate three-line description (under 600 characters). Example, only if verified:
1. Krikbuzz Live is a simulated T20 match centre with real-time scores, over predictions, leaderboard and moderated fan chat.
2. Built using FastAPI, SQLite, raw WebSockets, JWT and grounded LLM integration for commentary and match Q&A.
3. Next I would scale the WebSocket hub with Redis pub/sub and a durable event log.
Do not claim live AI or other features that are unavailable. Check README, architecture, secret safety, repo and live URL again. Submit well before 11:59 PM IST; links lock. The email says the walkthrough arrives 1–24 hours after submission, and you have 48 hours to complete it. Keep the service working until 31 January.

## Step 8 — Prepare for the 20-min AI walkthrough
Read main.py in these sections: authentication / model / engine (deliver) / WebSocket replay / prediction endpoint / chat / ask. Read static/app.js to understand the network and UI. Explain the flow in your own words:
- How are balls replayed? The socket passes the last seq. Register under the same lock as publication; capture high-water seq, send stored missing balls first, queue newer events, then drain. Browser deduplicates and reconnects on gaps.
- How are scores correct? A delivery commits score, ball, and prediction points in one SQLite transaction. Only legal deliveries increment balls. Overs are quotient and remainder; run rate is runs × 6 / legal balls.
- How is hallucination prevented? Commentary selects only verified alternatives derived from the ball. Ask classifies intent and backend calculates every number from persisted data; unknown questions are refused.
- How do you lock predictions? Lock and validate current available innings/over; unique database key prevents duplication. Score bucket at over completion.
- How are roles secure? Salted password hashes, expiring JWT, role lookup on server; signup always sets fan.
- What fails at 100k fans? Connection and queue memory, egress, SQLite write/replay throughput, model quotas. Proposed: single authoritative simulator, durable PostgreSQL ball log, multiple WebSocket gateways + Redis pub/sub, backpressure and recovery.
- Why single worker? In-memory hub and simulator are local to one process; otherwise duplicate simulators/split fanout.
- What's incomplete? Redis scale-out, AI summary, bonuses not implemented. Actual live LLM and hosted tests depend on deployment. Constrained commentary reuses AI-selected outcome lines. Render Free is not guaranteed always-on or persistent. Explain trade-offs truthfully.
