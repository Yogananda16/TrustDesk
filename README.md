# TrustDesk – Secure AI Assistant for Alumni and Advancement Teams

[![CI](https://github.com/Yogananda16/TrustDesk/actions/workflows/ci.yml/badge.svg)](https://github.com/Yogananda16/TrustDesk/actions/workflows/ci.yml)

**GitHub Repository:** https://github.com/Yogananda16/TrustDesk

**Status:** Phase 4 in progress – the Ask agent is built and served at `POST /ask`.

---

## 1. Project Overview

TrustDesk is a secure internal AI assistant for an alumni and advancement office. Staff ask questions in plain English, such as *"How many donors from the Class of 2010 gave last year?"*, and get answers with links to their sources.

**The problem:** these offices hold sensitive donor data that is messy (the same person appears twice), has strict access rules (a student caller should not see gift amounts), and needs answers that can be trusted. A generic chatbot guesses and ignores permissions.

**The approach:** each role sees only what it is allowed to see, every answer cites its sources or says "I don't know", and the AI never changes data without a person approving it.

All data is **synthetic**. No real alumni, donor, or staff information is used.

## 2. Architecture

The design is planned as small, testable layers. Only the first two are built so far.

1. **API:** FastAPI backend.
2. **Database:** PostgreSQL with pgvector. Row-level security enforces roles in the database itself (Phase 2).
3. **Tools:** read-only MCP tools the assistant can call (Phase 2).
4. **Retrieval (RAG):** search over policy documents, filtered by the user's role inside the database before anything is ranked, with source citations or "I don't know" (Phase 3). It uses a free local embedding model and merges vector and keyword search. Full design, tests, scores, and limits: [docs/rag.md](docs/rag.md).
5. **Ask agent:** a LangGraph agent that routes each question to the documents or to one read-only tool, and answers with citations (Phase 4). It has no way into the data except the tool runner.
6. **Human approval:** a dedupe workflow that proposes record merges and waits for a person to approve (Phase 5).
7. **Quality:** evals on a 100-question golden set, tracing, and a CI quality gate (Phase 6).

More detail, marked as planned until built: [architecture](docs/architecture/overview.md), [roles](docs/architecture/roles.md), [deployment](docs/architecture/deployment.md).

## 3. Tech Stack

| | Technologies |
|---|---|
| **Built** | Python 3.12, FastAPI, PostgreSQL + pgvector, SQLAlchemy + Alembic, Docker Compose, GitHub Actions, ruff, pytest, LangGraph |
| **Planned** | MCP, Claude, Langfuse, AWS (EC2) |

## 4. Build Phases and Status

| Phase | What gets built | Status |
|---|---|---|
| 0 | Repo setup: FastAPI `/health`, Docker Compose with Postgres + pgvector, CI | ✅ Done |
| 1 | Database schema, synthetic data, policy documents, 100-question golden set | ✅ Done |
| 2 | Roles, row-level security, read-only MCP tools | ✅ Done |
| 3 | Model wrapper + role-filtered RAG with citations | ✅ Done |
| 4 | LangGraph Ask agent | 🟡 In progress |
| 5 | Dedupe workflow with human approval | ⬜ Not started |
| 6 | Evals, chaos tests, CI quality gate | ⬜ Not started |
| 7 | AWS deploy + monitoring | ⬜ Not started |

Measured results (eval scores, cost per answer) will be added here as phases finish. Nothing is reported until it is measured.

## 5. Key Decisions

Each decision note covers the problem, the options, the choice, the cost, and the risks.

- [0001](docs/decisions/0001-postgres-pgvector-fastapi-docker-compose.md): Postgres + pgvector, FastAPI, Docker Compose
- [0002](docs/decisions/0002-python-project-setup.md): Python project setup (`pyproject.toml`, `src` layout, settings, ruff)
- [0003](docs/decisions/0003-docker-compose-local-stack.md): Docker stack (non-root user, localhost-only ports, no committed passwords)
- [0004](docs/decisions/0004-minimal-ci.md): Minimal CI (lint, tests, Docker build, caching)
- [0005](docs/decisions/0005-database-schema-and-migrations.md): Schema and Alembic migrations (rules enforced in the database)
- [0006](docs/decisions/0006-synthetic-data-generator.md): Seeded synthetic data with planted duplicates and a separate answer key
- [0007](docs/decisions/0007-policy-documents-and-tiers.md): Policy documents from real public sources, split into access tiers
- [0008](docs/decisions/0008-golden-question-set.md): 100-question golden set, computed from the data and checked with SQL
- [0009](docs/decisions/0009-roles-and-signed-tokens.md): Deny-by-default roles and signed tokens (admins cannot read gifts; nothing may write)
- [0010](docs/decisions/0010-row-level-security-and-masking.md): The same rules enforced again inside Postgres, with column masking
- [0011](docs/decisions/0011-read-only-tools-and-audit-log.md): Fixed read-only tools instead of free-form SQL, with every call written to an audit log
- [0012](docs/decisions/0012-model-wrapper.md): One wrapper for every model call, with retries, a hard spend cap, and a fake model for tests
- [0013](docs/decisions/0013-chunks-and-local-embeddings.md): Policy documents cut into citable chunks, free local embeddings, and the role filter enforced inside Postgres
- [0014](docs/decisions/0014-role-filtered-retrieval-and-abstaining.md): Role-filtered hybrid search, citations that must point at a shown chunk, and an abstain rule scored on the golden set
- [0015](docs/decisions/0015-ask-agent-graph.md): The Ask agent as a short, fixed graph: one tool call, only the caller's tools shown, every call through the audited tool runner
- [0016](docs/decisions/0016-ask-endpoint.md): `POST /ask` returns the answer and its evidence, not the agent's internals
- [0017](docs/decisions/0017-bge-local-embedder.md): A small local embedding model replaces word hashing, with old and new scores compared

## 6. Development Approach

I build one small pull request at a time, and every phase ends with a decision note and a note on what broke. I also match the model to the task, to keep cost and token use down:

| Phase | Model and effort |
|---|---|
| 1 Data | Sonnet, Medium |
| 2 Roles and security | Opus, High |
| 3 RAG | Sonnet or Opus, Medium |
| 4 Ask agent | Opus, High |
| 5 Dedupe | Sonnet, Medium |
| 6 Evals | Opus, Medium to High |
| 7 Deploy | Sonnet, Medium |

What I learned along the way is in [docs/learning](docs/learning/README.md).

## 7. Data Privacy and Limitations

All records are synthetic. Sensitive fields are meant to stay out of reach of roles that should not see them, in the database and in retrieval. The assistant gets read-only tools, and every data change needs a person's approval.

This project demonstrates an approach, not a production system. It has not been tested on real advancement data.

## 8. Run It Locally

You need Python 3.12 or newer, and Docker Desktop for the full stack. These commands are for Windows PowerShell, run from the repo folder.

**API only:**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
copy .env.example .env
uvicorn backend.main:app --reload
```

Open http://localhost:8000/health and you should see `{"status":"ok"}`. If PowerShell blocks the activate script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

**API + Postgres with Docker:**

```powershell
docker compose --env-file .env -f docker/compose.yml up --build
```

Postgres is reachable only from your own computer. Stop it with `Ctrl+C`, then `docker compose --env-file .env -f docker/compose.yml down` (add `-v` to delete the database volume).

**Create the database tables** (stack running, virtual environment active):

```powershell
alembic -c src/backend/db/alembic.ini upgrade head
```

This creates `staff_users`, `alumni`, `gifts`, `events`, and `event_attendance`. Undo with `alembic -c src/backend/db/alembic.ini downgrade base`.

**Generate and load the synthetic data** (tables created):

```powershell
python -m data.generators --load
```

This writes about 5,000 fake alumni with gifts and events, and loads them. The answer key for the planted duplicates is written to `data/generated/` and is never loaded into the database. Add `--replace` to start over. Details: [data/generators](data/generators/README.md).

**Sign in as a role** (local development only):

```powershell
python -m backend.auth.issue_token --staff-id 2 --role data_steward
```

This prints a token and the permissions that role has. Send it as `Authorization: Bearer <token>` and check it at http://localhost:8000/auth/whoami. Who may do what is in [roles and access](docs/architecture/roles.md).

**See what one role can read:**

```powershell
python scripts\try_as_role.py --role student_caller --staff-id 9 --show gifts
```

Nothing comes back, because a student caller has no gift permission, and Postgres applies that rule itself. [Trying the permission rules by hand](docs/manual-testing.md) walks through every role this way and names the automated test behind each step.

**Call a tool over HTTP, the same way the assistant will:**

```powershell
curl -X POST http://localhost:8000/tools/find_alumni -H "Authorization: Bearer <token>" -H "Content-Type: application/json" -d "{\"limit\": 3}"
```

`GET /tools` lists what the signed-in role may call, and `GET /audit` (admin only) shows the trail every call leaves behind, allowed or refused. See [docs/manual-testing.md](docs/manual-testing.md).

**Look inside the database:**

```powershell
docker compose --env-file .env -f docker/compose.yml exec db psql -U trustdesk -d trustdesk
```

[docs/inspect-database.md](docs/inspect-database.md) is a short tour: the tables, a duplicate pair side by side, who gives the most, and the masked view's definition.

**Lint and test:**

```powershell
ruff check .
ruff format --check .
pytest
```

`pytest` on its own skips the tests that need a database. Set `TRUSTDESK_TEST_DATABASE_URL` to a throwaway database to run them all; CI always does, and fails rather than skips if it is missing.

## 9. Repository Structure

```
src/backend/   FastAPI service: api, agents, rag, dedupe, tools_mcp, llm_gateway, auth, db, guardrails, core
src/frontend/  staff chat and approval screens (planned)
data/          synthetic data: generators, policies, golden question set
evals/         quality, safety, and cost checks
scripts/       small command line helpers for local work
tests/         unit, integration, security
deployment/    aws, monitoring
docker/        Dockerfile and Compose files
docs/          architecture, decisions, breaks, learning, diagrams
```

---

**Developed by Yogananda Manjunath**  
MS in Data Science | University of New Haven
