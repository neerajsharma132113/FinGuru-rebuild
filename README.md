# FinGuru

![CI](https://github.com/neerajsharma132113/FinGuru-rebuild/actions/workflows/ci.yml/badge.svg)

A personal finance app I am building step by step to learn backend, frontend, applied ML, retrieval and agent workflows.
It uses synthetic data only. Nothing here is financial advice.

## Live demo

- App: https://finguru-17l0.onrender.com
- API docs: https://finguru-api.onrender.com/docs

It runs on Render's free plan, so:

- the first request after a quiet period can take about a minute while the server wakes up (the site pings the API as soon as it opens to start that early)
- click **Try the demo** on the sign-in page to look around without signing up. The demo account is shared, and its sample data is reset every time someone clicks the button
- the app can use PostgreSQL (`DATABASE_URL`). Without it, it falls back to a temporary SQLite file that is erased whenever the server restarts or redeploys
- signups are capped (`MAX_USERS`), so use a made-up email and made-up data only

## What it does

- **Accounts:** landing page, create account, sign in (Argon2 password hashing, JWT), and a one-click demo account with sample data
- **Transactions:** add, edit and delete income and expenses, private to each user
- **Overview:** latest-month income, expenses, savings and savings rate, a compact monthly chart, recent transactions
- **Budgets:** a monthly limit per category, a progress bar, a warning at 80% and an alert badge in the menu when a budget is nearly used or exceeded
- **Goals:** savings goals with a target and an optional deadline, add money over time, and the monthly amount needed to finish on time
- **Report:** a monthly summary (income, expenses, savings rate, top categories, budgets) with a CSV download and print / save as PDF
- **Import:** upload a bank statement CSV, check a preview with suggested categories (keyword rules, not ML), skip rows that are already saved, then import
- **Loans:** EMI calculator, repayment schedule, affordability, and a "what if I take this loan" scenario
- **Digital Twin:** what-if scenarios (income change, new loan) with before/after comparison
- **Next Best Action:** readable rules (HELP, WARN, SAVE, NO ACTION), each result includes the reason and the numbers behind it
- **Health check:** a workflow that summarizes the latest month, the savings trend and the next action. Built twice: as a plain function and as a LangGraph graph; a test checks both give identical results
- **Risk Analyzer:** a model trained on synthetic data scores a transaction and lists the main factors. It flags for review and never blocks anything
- **Ask (retrieval chat):** answers only from fifteen short notes written for this project, shows the source passages, and says "not found" instead of guessing. An optional AI-written answer is available when the server has an AI provider set up (off by default, see below)
- **Light and dark theme, and a mobile layout**
- **MCP server:** three read-only tools (EMI calculator, next action, loan comparison) that wrap the same tested functions
- **Docker:** `docker compose up --build` starts the website, the API and PostgreSQL (see below)

### Screenshots

![Landing page](docs/screenshots/landing.png)

![Overview](docs/screenshots/overview.png)

![Risk Analyzer](docs/screenshots/risk-analyzer.png)

![Ask](docs/screenshots/ask.png)

*Screenshots use a demo account with made-up data. They were taken before Budgets, Goals, Report and Import were added.*

## Architecture

```
React (Vite) --HTTP+JWT--> FastAPI --> service functions (finance.py, fraud.py, rag.py, workflow.py)
                                   --> SQLite or PostgreSQL (users, transactions, budgets, goals)
MCP server (stdio) -----------------> the same service functions (no database access)
```

Diagrams: [docs/architecture.md](docs/architecture.md)

Rules I followed: all arithmetic lives in plain, tested Python functions; the API and MCP tools only validate inputs and call them.

## Deployment (Render, free plan)

- **API:** a web service. The build command installs `backend/requirements.txt`, then generates the synthetic data and trains the Risk Analyzer model on the server, so the model file is never committed. The start command runs uvicorn from the `backend` folder.
- **Frontend:** a static site built with Vite. `VITE_API_URL` is baked in at build time, and a rewrite rule (`/*` to `/index.html`) makes page refreshes work.
- **Settings on the server:** `SECRET_KEY`, `CORS_ORIGINS`, `MAX_USERS`, `PYTHON_VERSION` and optionally `DATABASE_URL` (a PostgreSQL address, for example from Neon's free plan) are set in the Render dashboard, never in the repository.
- Render builds the app itself. The Dockerfiles in this repository are for running everything locally and for the CI check.
- Every push to `main` redeploys both services, which also erases the demo data.

## Security

- Argon2 password hashing, JWT access tokens (30 minutes), per-user data isolation (every query filters by the user id from the token; edit and delete check ownership in the SQL)
- Login rate limiting: 5 failed attempts lock an email for 15 minutes
- Signup cap (`MAX_USERS`) so a public demo cannot be flooded
- Input limits on every endpoint, and again inside the service functions, so MCP and the graph are protected too
- CORS allows only the origins listed in `CORS_ORIGINS`
- Hostile-input tests: SQL injection text, oversized fields, forged and unsigned tokens, `inf`/`nan`/huge numbers. Writing them found 9 real failures (crashes and unbounded values), which were then fixed
- Import limits: at most 500 rows per upload, a 500,000 character file limit, and 5,000 saved transactions per user. CSV downloads neutralize cell text that starts with `=`, `+`, `-` or `@`, so a spreadsheet cannot run it as a formula
- The demo account cannot be claimed: its email is not accepted by the signup form, and its password is random and never shown
- The MCP tools are read-only and never touch the database

## Risk Analyzer model results (synthetic data)

Data: 10,000 generated transactions, 2% fraud, fixed seed. Test set: 2,000 rows with 40 fraud cases.

| Approach | Precision | Recall | PR-AUC |
|---|---|---|---|
| Rule: amount above 3000 | 0.185 | 0.375 | 0.319 |
| Isolation Forest (never sees labels) | 0.698 | 0.75 | 0.794 |
| Logistic Regression, threshold 0.5 | 0.293 | 0.90 | 0.862 |
| Logistic Regression, threshold 0.95 (chosen on a validation set) | 0.78 | 0.80 | n/a |

How to read this:

- I generated the data, so the fraud patterns are my own assumptions. These numbers show the workflow, not real-world accuracy.
- With 40 fraud cases in the test set, one case moves recall by 2.5 points.
- The threshold was chosen on 32 validation fraud cases and was the last value in my search grid.
- Isolation Forest was told the true fraud rate (`contamination=0.02`), which would be unknown in real life.
- The tuned row comes from a separate run that trains on a smaller training set (a validation set was held out), so its 0.5-threshold precision is 0.308 and not 0.293.

## Retrieval results (15 short notes)

Search is hybrid TF-IDF: word matching with simple stemming and a few everyday synonyms, plus character matching so a typo like "intrest" still works. The notes are split into 34 chunks. Evaluated on 81 questions I wrote: 45 "dev" questions used while tuning and 36 "test" questions I wrote before tuning and did not use for it. Run `python eval_retrieval.py` in `backend` to reproduce this.

| Search | Dev top-1 | Test top-1 | Test top-3 | Out-of-scope questions correctly empty |
|---|---|---|---|---|
| First version (plain TF-IDF) | 34/41 | 19/31 (61%) | 21/31 | 9/9 |
| Current | 40/41 | 26/31 (84%) | 28/31 | 9/9 |

How to read this:

- I wrote the notes and both question sets, so the test set is not fully independent. Treat the numbers as a rough signal, not as a benchmark.
- The 5 test questions it still misses are mostly paraphrases, for example "How can I see where my money is going?". Embeddings would help but were not built.
- The numbers above measure retrieval only. There is no vector database and no embeddings. The index is built in memory when the app starts (about 20 ms). The optional AI answer sits on top of this retrieval and has no accuracy numbers, because I could not evaluate it without a paid or personal AI key.
- "Which mutual fund should I buy?" now returns the fund note, which says the app cannot recommend a fund. It is not treated as out of scope any more.
- The notes are general education. They do not cover tax, regulations or current interest rates.

## Run locally (Windows PowerShell)

Backend:

```powershell
uv venv --python 3.11 .venv
.venv\Scripts\Activate.ps1
cd backend
uv pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Settings in `backend/.env`:

| Variable | Meaning |
|---|---|
| `SECRET_KEY` | Long random value used to sign tokens (required) |
| `DB_FILE` | SQLite file name (default `finguru.db`) |
| `DATABASE_URL` | Optional. A PostgreSQL address. If it is set, the app uses PostgreSQL instead of the SQLite file |
| `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | Optional. All three turn on AI-written answers on the Ask page (see below) |
| `LLM_DAILY_LIMIT`, `LLM_USER_HOURLY_LIMIT`, `LLM_MAX_TOKENS` | Optional. AI answers per day for everyone (default 200), per person per hour (default 10), and the reply size (default 800) |
| `CORS_ORIGINS` | Comma-separated list of allowed frontend addresses |
| `MAX_USERS` | Maximum number of accounts (default 200); further signups are refused |

Generate a secret key with:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

Create the Risk Analyzer model (from the project root):

```powershell
uv pip install -r ml\requirements.txt
python ml\generate_data.py
python ml\train_final.py
```

Start the API (from `backend`), then open http://127.0.0.1:8000/docs :

```powershell
python -m uvicorn app.main:app --reload
```

Frontend (second window). `VITE_API_URL` is optional and defaults to `http://127.0.0.1:8000`:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173

MCP server (from `backend`, normally launched by an MCP client):

```powershell
python mcp_server.py
python try_client.py
```

`requirements.txt` lists what the API needs to run. `requirements-dev.txt` adds tests, LangGraph and the MCP server.

## Optional: AI-written answers

By default the Ask page only shows the matching passages. If you set `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL` on the server, a tick box appears: **Write the answer with AI**. Any OpenAI-compatible provider works, for example Google's Gemini API at `https://generativelanguage.googleapis.com/v1beta/openai` (copy a current model name from the provider's own documentation).

How it is kept safe:

- It is off unless the server is set up **and** the person ticks the box for that question.
- The search runs first. If the notes have nothing relevant, the AI is never called, so out-of-scope questions still get "not found".
- Only the question and the 1 to 3 matching passages are sent. No transactions, accounts or emails.
- The model is told to use only those passages, to answer `NOT_FOUND` otherwise, and to treat the question as untrusted text. The answer shows the passages next to it, with their numbers.
- If the provider fails, times out or a limit is reached, the page falls back to the plain passages.
- Limits: 200 AI answers a day for everyone and 10 an hour per person (both adjustable). They are counted in memory, so they reset when the server restarts.
- The key stays in the server settings and is never sent to the browser or written to the logs.

**Privacy:** the question leaves your server. Free tiers of some providers use submitted text to improve their products, and some do not allow it for users in certain regions or for apps used by under-18s. Read your provider's current terms before turning this on for a public site. The Ask page tells people not to type personal details.

## Run with Docker

This starts the website, the API and a PostgreSQL database with one command. You need Docker Desktop.

```powershell
copy .env.example .env
# open .env and set SECRET_KEY to a long random value
docker compose up --build
```

Then open http://localhost:8080 (API docs: http://localhost:8000/docs). The first build takes a few minutes because it also trains the Risk Analyzer model. Your data is kept in a Docker volume; `docker compose down -v` deletes it.

The database password in `docker-compose.yml` is for local use only. Never reuse it anywhere real.

## Run tests

```powershell
cd backend
python -m pytest -q
```

By default the tests use SQLite. To run the same tests on PostgreSQL, point `TEST_DATABASE_URL` at an empty database whose name contains "test" (the tests wipe it):

```powershell
$env:TEST_DATABASE_URL = "postgresql://user:password@localhost:5432/finguru_test"
python -m pytest -q
```

The CI workflow runs both. Your real `DATABASE_URL` is ignored while tests run.

## Known limitations

- Anyone can create an account (up to `MAX_USERS`), and there is no email verification or per-IP signup limit
- Login rate limiting is in memory: it resets on restart and is per email only (no IP limit)
- The access token lives in memory, so refreshing the page logs you out; tokens cannot be revoked
- No migration tool: tables are created at startup with `CREATE TABLE IF NOT EXISTS`, so changing an existing table needs a manual step
- Without `DATABASE_URL` the app uses SQLite, and on Render's free plan that data is erased on every restart or redeploy
- Neon's free database sleeps when idle, so the first request after a quiet period is slower
- The Risk Analyzer model is trained on synthetic data and has not been tested on real transactions
- Next Best Action thresholds (40% EMI share, 3-month emergency fund) are assumptions, not professional advice
- The Ask chat answers each question on its own (no memory of earlier messages)
- Import suggests categories with keyword rules written for common Indian merchants. It does not learn, and it will miss unfamiliar names
- Budgets and the report use the server's date for "this month"

## Planned, not built

- Embedding-based retrieval (for example with pgvector)
- A migration tool such as Alembic, end-to-end tests, email verification