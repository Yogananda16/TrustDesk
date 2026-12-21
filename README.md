# TrustDesk – A Role-Safe AI Assistant for Alumni and Advancement Teams

[![CI](https://github.com/Yogananda16/TrustDesk/actions/workflows/ci.yml/badge.svg)](https://github.com/Yogananda16/TrustDesk/actions/workflows/ci.yml)

**Technologies:** Python, FastAPI, PostgreSQL + pgvector, LangGraph, Docker Compose, GitHub Actions
**GitHub Repository:** https://github.com/Yogananda16/TrustDesk
**Live demo:** private, invite-only at https://trustdesk.duckdns.org/app/ (access code on request)

> Staff ask questions in plain English and get answers with sources. Each person sees only what their role allows, and the AI never changes a record without a person approving it.

![TrustDesk home page](docs/img/home.png)

---

## 1. Project Overview

An alumni and advancement office holds sensitive donor data. That data is messy (the same person often appears twice), it has strict access rules (a student caller should not see gift amounts), and people need answers they can trust. A general chatbot guesses and ignores permissions.

TrustDesk is my answer to that. It is a small internal tool with three promises:

| Promise | How it is kept |
|---|---|
| **Each role sees only its own data** | Rules are checked in the API and again inside Postgres (row-level security), so a bug in one layer does not leak data. |
| **Every answer shows its source, or says "I don't know"** | Answers cite the policy document or the records they came from. The assistant declines when it has nothing solid. |
| **The AI never changes data on its own** | There is no write permission anywhere. A duplicate can only be *suggested*, and a second person approves or rejects it. |

All data is **synthetic**. No real alumni, donor or staff information is used.

## 2. Who Uses It and What They See

The demo has four test people, one per role. Pick one on the home page and the whole app changes to match that person's access.

| Person | Role | Can see | Cannot see | Can do |
|---|---|---|---|---|
| **Maya Chen** | Student caller | Names, class years, school, status, events, public documents | Gifts, contact details, staff and HR documents | Look people up and ask questions |
| **Daniel Rivera** | Gift officer | His own alumni in full: gifts, pledges, contact details | Other officers' alumni, HR documents | Suggest duplicate merges (only for his own records) |
| **Priya Nair** | Data steward | All alumni, gifts, contact details | HR documents | Suggest merges, approve or reject them (never her own) |
| **Elena Brooks** | Director | Everything, including the audit log | The staff account list | Read only. She cannot suggest or decide merges |

A field a role may not see is not hidden quietly. It shows a red **Not permitted** mark, so the person knows something is closed to them and why.

**Maya's view.** The same alumni list, with gift and location columns closed:

![Alumni list as a student caller, with Not permitted marks](docs/img/alumni-list-masked.png)

**Daniel's view.** The same app, but his own donors and gifts are open to him:

![Dashboard as a gift officer](docs/img/dashboard-gift-officer.png)

## 3. How It Works

```mermaid
flowchart LR
    U[Staff member] --> W[Web app]
    W --> API[FastAPI service<br/>signed token, permission check]
    API --> T[Read-only tools<br/>fixed list, audit-logged]
    API --> A[Ask agent<br/>LangGraph]
    A --> R[Role-filtered retrieval<br/>policy documents]
    A --> T
    A --> M[Model gateway<br/>retries, spend cap]
    T --> DB[(PostgreSQL + pgvector<br/>row-level security)]
    R --> DB
    API --> D[Duplicate review<br/>matcher, proposals, approval]
    D --> DB
```

| Layer | What it does | Where to read more |
|---|---|---|
| **Roles and tokens** | Deny by default. A signed token says who you are and what role you hold. | [roles.md](docs/architecture/roles.md) |
| **Row-level security** | Postgres applies the same rules itself and blanks contact details for roles that may not read them. | [decision 0010](docs/decisions/0010-row-level-security-and-masking.md) |
| **Read-only tools** | The assistant can only call a fixed list of lookups. Every call, allowed or refused, is written to an audit log. | [decision 0011](docs/decisions/0011-read-only-tools-and-audit-log.md) |
| **Cited RAG** | Policy documents are cut into chunks and searched by meaning and by keyword. The role filter runs *inside the database before ranking*, so text a role may not read never reaches the model. | [rag.md](docs/rag.md) |
| **Ask agent** | A short, fixed LangGraph graph: route the question, call at most one tool, write an answer with citations, or decline. | [decision 0015](docs/decisions/0015-ask-agent-graph.md) |
| **Duplicate cleanup** | A rule-based matcher scores pairs of records and gives the reasons. A person approves or rejects. Approval records a decision only. | [decision 0018](docs/decisions/0018-rule-based-duplicate-matcher.md), [0020](docs/decisions/0020-duplicate-review-api.md) |

### Duplicate cleanup with a human in the loop

Priya sees each suggested pair side by side, with the reasons the matcher gave and the differing fields highlighted. A second person must decide, so Daniel's suggestions wait for Priya, and nobody can approve their own.

![Duplicate suggestions screen](docs/img/duplicates.png)

How well the matcher does on the synthetic data (250 planted duplicate pairs, 50 lookalike pairs that are different people):

| | Seed 42 (used to tune) | Seed 7 (checked once, afterwards) |
|---|---|---|
| Real duplicates found | 250 of 250 | 250 of 250 |
| Precision | 1.000 | 0.984 |
| Recall | 1.000 | 1.000 |
| Lookalikes wrongly proposed | 0 of 50 | 0 of 50 |

A perfect score on the tuning data says little, because my generator makes simple changes. The seed 7 run is the more honest number, and decision 0018 explains the four pairs it got wrong. Run it yourself: `python -m backend.dedupe.measure --seed 42`.

### Ask

The assistant panel sits beside every page. It suggests one question that works and one that should be refused for the signed-in role. It needs a real model provider to answer (Groq, xAI or Anthropic, set in `.env`). Without one, a built-in stand-in model declines every question, which is what CI uses.

## 4. How I Work

This is the part I care about most. I treat the build as a series of small, reviewable decisions.

| Habit | What it looks like here |
|---|---|
| **Plan first, then build in phases** | Eight phases, from repo setup to deployment (table below). Each one ends with something that runs. |
| **One small pull request at a time** | About 40 pull requests, each reviewed and merged before the next starts. |
| **Write down the trade-off** | Every real choice has a numbered note covering the problem, the options, my choice, what it costs and the risks. There are 28 in [docs/decisions](docs/decisions/README.md). |
| **Think about the user first** | For each feature I ask who uses it, what they click and what they should see (allowed, masked, refused) before writing code. |
| **Test the rules on purpose** | `tests/security/` tries to break the permissions: wrong role, wrong rows, a tool the role should not have. Over 300 test functions run in CI, against a real Postgres. |
| **Measure, then report** | Numbers like the matcher scores above come from a command you can rerun. If it is not measured, the docs say so. |
| **Say what is weak** | Each decision note ends with costs and risks, and the Limitations section below is the honest short list. |
| **Keep cost in view** | One gateway for every model call with a hard spend cap, a daily request limit on the demo, and notes on cost in [docs/learning](docs/learning/cost-and-context.md). |

### Build phases

| Phase | What gets built | Status |
|---|---|---|
| 0 | Repo setup: FastAPI, Docker Compose with Postgres + pgvector, CI | ✅ Done |
| 1 | Schema, synthetic data, policy documents, 100-question golden set | ✅ Done |
| 2 | Roles, row-level security, read-only tools, audit log | ✅ Done |
| 3 | Model gateway, local embeddings, role-filtered RAG with citations | ✅ Done |
| 4 | LangGraph Ask agent and `POST /ask` | ✅ Done |
| 5 | Duplicate matcher, proposals, human approval | ✅ Done |
| 6 | Automated evals, chaos tests, CI quality gate | ⬜ Planned |
| 7 | Web app, deployment and monitoring | 🟡 Web app and private deployment done; monitoring planned |

## 5. Tech Stack

| Area | Technologies |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy, Alembic |
| Database | PostgreSQL with pgvector, row-level security |
| AI | LangGraph, a model gateway over Groq, xAI or Anthropic, local BGE embeddings |
| Front end | Plain HTML and JavaScript, no build step |
| Delivery | Docker Compose, Caddy (HTTPS), GitHub Actions, ruff, pytest |

## 6. Quick Start

You need Python 3.12 or newer and Docker Desktop. Commands are for Windows PowerShell, run from the repo folder.

```powershell
copy .env.example .env          # then set a long random TRUSTDESK_JWT_SECRET
docker compose --env-file .env -f docker/compose.yml up --build -d
alembic -c src/backend/db/alembic.ini upgrade head
python -m data.generators --load
python scripts\seed_demo_duplicates.py
```

Open http://localhost:8000/app/ and pick a person. For the Ask panel to answer, also set a model provider in `.env` (see the comments in `.env.example`).

```powershell
ruff check .
ruff format --check .
pytest
```

`pytest` skips database tests unless `TRUSTDESK_TEST_DATABASE_URL` points to a throwaway database. CI always sets it and fails rather than skips.

Guided tours: [trying the permission rules by hand](docs/manual-testing.md), [looking inside the database](docs/inspect-database.md), [deploying to AWS](docs/deploy-aws.md).

## 7. Security and Privacy

- **Synthetic data only.** Nothing here comes from a real person or office.
- **Deny by default.** A role has only the permissions written for it. Not signed in is `401`, not allowed is `403`.
- **Two layers of enforcement.** The API checks the permission, and Postgres row-level security checks it again.
- **No write permission exists.** Approving a duplicate records a decision and changes no alumni row. A record that changed after it was suggested cannot be approved.
- **Separation of duties.** Nobody decides on their own suggestion, and the director reads everything but decides nothing.
- **Everything is logged.** Each tool call, allowed or refused, lands in an audit log that only the director can read.
- **Secrets stay in `.env`.** Nothing sensitive is committed. The public demo needs a shared access code and rate-limits sign-in and Ask.

## 8. Limitations

I would rather say these myself than have them found.

- This shows an approach. It has not been tried on real advancement data.
- The agent makes **one tool call per question**, so "find a donor, then their gifts" is not possible yet.
- Choosing the right tool and wording the answer with a real model are **not yet measured**. The automated evals are the next step.
- Prompt injection has one layer of defence and no adversarial tests.
- The "I don't know" thresholds were tuned on the same golden set, with no separate held-out set.
- Matcher scores come from my own generator, so real data will be harder. The weights are hand-set.
- Rate limits and the daily cap live in memory and reset on restart.
- The director cannot see the duplicate queue yet, because there is no read-only permission for it.
- The browser pages have been checked by hand, with no automated browser tests.

## 9. Repository Map

```
src/backend/   FastAPI service: api, auth, agents, rag, dedupe, tools_mcp, llm_gateway, db, office, web
data/          synthetic data generators, policy documents, 100-question golden set
evals/         evaluation plans (the automated gate is next)
scripts/       helpers: ask from the command line, try a role, seed demo duplicates
tests/         unit, integration, security
docker/        Dockerfile, local and production Compose files, Caddy config
docs/          architecture, decisions, learning notes, manual testing, status
```

Start with [docs/STATUS.md](docs/STATUS.md) for the current state, [docs/decisions](docs/decisions/README.md) for why things are built this way, and [docs/learning](docs/learning/README.md) for short notes on the concepts behind it.

---

**Developed by Yogananda Manjunath**  
MS in Data Science | University of New Haven
