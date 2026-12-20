# TrustDesk – Secure AI Assistant for Alumni and Advancement Teams

[![CI](https://github.com/Yogananda16/TrustDesk/actions/workflows/ci.yml/badge.svg)](https://github.com/Yogananda16/TrustDesk/actions/workflows/ci.yml)

**Technologies (planned):** Python, FastAPI, PostgreSQL + pgvector, LangGraph, MCP, Claude, Langfuse, Docker Compose, GitHub Actions, AWS

**GitHub Repository:** https://github.com/Yogananda16/TrustDesk

**Status:** Phase 1 – synthetic data and database schema (in progress)

---

## 1. Project Overview

TrustDesk is a secure internal AI assistant for an alumni and advancement office. Staff ask questions in plain English, such as *"How many donors from the Class of 2010 gave last year?"* or *"What is our policy for updating a deceased alum's record?"*, and get answers with links to the sources they came from.

Advancement offices hold large, sensitive databases of alumni, donors, and gifts. Staff need fast answers, but the data is often messy (the same person appears twice with a slightly different name or email), access rules matter (a student caller should not see gift amounts that a gift officer can), and generic chatbots tend to guess instead of saying "I don't know."

I am building TrustDesk to show how an AI assistant can be useful to staff while staying safe: it only shows what each role is allowed to see, it cites its sources, and it never changes data without a person approving the change first.

## 2. Dataset

The project uses a **synthetic dataset** only. No real alumni, donor, or staff information is used anywhere.

The planned dataset (built in Phase 1) includes:

- **Alumni records** with class year, school, contact details, and status
- **Gift records** linked to alumni
- **Staff users and roles** (for example, student caller, gift officer, data steward, admin)
- **Policy documents** for the assistant to search
- **Planted data problems on purpose**, such as duplicate people and messy fields, so the dedupe workflow has real work to do
- **A 100-question golden set** of questions with known correct answers, used to test the assistant

Final record counts will be added here when Phase 1 is complete.

## 3. Architecture and Methodology

TrustDesk is planned as a set of small, testable layers:

1. **API:** a FastAPI service that the chat interface, tests, and AI agent all talk to.
2. **Database:** PostgreSQL with pgvector, so records, documents, and search embeddings live in one place. Row-level security enforces roles inside the database, not only in the app.
3. **Tools:** read-only MCP tools the assistant can call, such as "look up a record" or "run an approved report."
4. **Retrieval (RAG):** search over policy documents and records, filtered by the user's role *before* anything reaches the model. Every answer shows source chips.
5. **Ask agent:** a LangGraph agent that plans, calls tools, and answers with citations, or says it does not know.
6. **Human approval:** a dedupe workflow that proposes record merges and waits for a person to approve or reject each one.
7. **Quality and monitoring:** evals on the golden set, tracing with Langfuse, chaos tests, and a CI quality gate.

Claude is the default model, with a lower-cost model option for cost comparison.

More detail (all marked as planned until built): [architecture overview](docs/architecture/overview.md), [roles and access](docs/architecture/roles.md), and [deployment plan](docs/architecture/deployment.md).

Each important choice is written up in [`docs/decisions/`](docs/decisions/), and each thing that breaks along the way is written up in [`docs/breaks/`](docs/breaks/).

## 4. Build Phases and Status

| Phase | What gets built | Status |
|---|---|---|
| 0 | Repository setup: folders, FastAPI `/health`, Docker Compose with Postgres + pgvector, CI | ✅ Done |
| 1 | Synthetic data generator + 100-question golden set | 🔄 In progress (schema done; data next) |
| 2 | Roles, row-level security, and read-only MCP tools | ⬜ Not started |
| 3 | Model wrapper + role-filtered RAG with source citations | ⬜ Not started |
| 4 | LangGraph Ask agent | ⬜ Not started |
| 5 | Dedupe workflow with human approval | ⬜ Not started |
| 6 | Evals, chaos tests, and a CI quality gate | ⬜ Not started |
| 7 | AWS deploy + monitoring | ⬜ Not started |

Each phase ends with a short note on what was built, why, and what broke.

## 5. Planned Results and Impact

When complete, TrustDesk is designed to:

- **Answer staff questions faster**, with a source link on every answer.
- **Respect access rules**, so each role only sees the data it is allowed to see.
- **Clean up duplicate records safely**, with a person approving every merge.
- **Prove its quality with numbers**, using evals for accuracy, citation correctness, permission leaks, and cost per answer.

Measured results will be added here as each phase is finished.

## 6. Demo

Screenshots and a short walkthrough will be added once the Ask agent (Phase 4) is working. The deployed version will be private and invite-only.

## 7. Data Privacy and Limitations

All records in this project are **synthetic**.

The design keeps sensitive fields out of reach of roles that should not see them, both in the database (row-level security) and in retrieval (role filtering before the model sees any text). The assistant has read-only tools, and any change to data must be approved by a person.

This project demonstrates an approach, not a production system. It has not been tested on real advancement data, and its results on synthetic data may not match results on real, messier data.

## 8. Relevance to AI Solutions in Advancement

This project demonstrates how I approach bringing AI into a team that works with sensitive data:

**Understand the users → Protect the data → Build small, testable pieces → Keep a human in the loop → Measure and explain the results**

## 9. Run It Locally

Works today: the backend starts and answers `GET /health`, it can run in Docker next to Postgres, and the database tables can be created. Nothing else is built yet.

You need Python 3.12 or newer. These commands are for Windows PowerShell, run from the repo folder (for example `D:\TrustDesk`).

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
copy .env.example .env
uvicorn backend.main:app --reload
```

Open http://localhost:8000/health and you should see `{"status":"ok"}`. Interactive API docs are at http://localhost:8000/docs.

If PowerShell blocks the activate script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and try again.

### Run with Docker (backend + Postgres with pgvector)

You need Docker Desktop running. Run these from the repo folder:

```powershell
copy .env.example .env
docker compose --env-file .env -f docker/compose.yml up --build
```

The first run downloads images and takes a few minutes. When it is up, http://localhost:8000/health should return `{"status":"ok"}`. Postgres is available only on your own computer at `localhost:5432`, with the user, password, and database name from your `.env`. There are no tables yet.

Stop it with `Ctrl+C`, then run `docker compose --env-file .env -f docker/compose.yml down`. Add `-v` to also delete the database volume.

### Create the database tables

With the Docker stack running, in a second PowerShell window (and the virtual environment active):

```powershell
alembic -c src/backend/db/alembic.ini upgrade head
```

This reads `TRUSTDESK_DATABASE_URL` from your `.env` and creates five tables: `staff_users`, `alumni`, `gifts`, `events`, and `event_attendance`. They are empty until the data generator lands. To check, run `docker compose --env-file .env -f docker/compose.yml exec db psql -U trustdesk -d trustdesk -c "\dt"`. To undo, run `alembic -c src/backend/db/alembic.ini downgrade base`.

Run the checks:

```powershell
ruff check .
ruff format --check .
pytest
```

## 10. Repository Structure

```
src/
  backend/        FastAPI service: api, agents, rag, tools_mcp, llm_gateway, auth, db, guardrails, core
  frontend/       staff chat and approval screens
data/             synthetic data: generators, policies, golden (100-question set)
evals/            quality, safety, and cost checks
tests/            unit, integration, security
deployment/       aws, monitoring
docker/           Dockerfiles and Compose files
docs/             architecture, decisions, breaks, diagrams
scripts/          helper scripts for local work
.github/workflows CI
```

Each folder has a short README saying what goes in it.

---

**Developed by Yogananda Manjunath**  
MS in Data Science | University of New Haven
