# TrustDesk – A Role-Safe AI Assistant for Alumni and Advancement Teams

[![CI](https://github.com/Yogananda16/TrustDesk/actions/workflows/ci.yml/badge.svg)](https://github.com/Yogananda16/TrustDesk/actions/workflows/ci.yml)

**Technologies:** Python, FastAPI, PostgreSQL + pgvector, LangGraph, Docker Compose

**GitHub Repository:** https://github.com/Yogananda16/TrustDesk

**Live demo:** private, invite-only at https://trustdesk.duckdns.org/app/ (access code on request)

**In 30 Seconds** - Staff ask questions in plain English and get answers with sources. Each person sees only what their role allows, and the AI never changes a record without a person approving it.

![TrustDesk home page](docs/img/home.png)

## 1. What It Is and Why I Built It

An alumni and advancement office holds sensitive donor data that is messy (the same person appears twice), has strict access rules (a student caller should not see gift amounts), and needs answers people can trust. A general chatbot guesses and ignores permissions. TrustDesk keeps three promises:

- **Each role sees only its own data.** Checked in the API and again inside Postgres.
- **Every answer cites its source, or says "I don't know".**
- **The AI never changes data.** A duplicate can only be suggested, and a second person decides.

All data is **synthetic**.

## 2. Who Sees What

Four test people, one per role. A closed field shows a red **Not permitted** mark instead of disappearing.

| Person | Role | Sees | Does not see |
|---|---|---|---|
| **Maya Chen** | Student caller | Names, class years, events, public documents | Gifts, contact details, HR documents |
| **Daniel Rivera** | Gift officer | His own alumni in full, with gifts | Other officers' alumni, HR documents |
| **Priya Nair** | Data steward | All alumni and gifts; approves or rejects merges | HR documents; her own suggestions |
| **Elena Brooks** | Director | Everything, including the audit log | Nothing is closed to her, and she changes nothing |

Full rules: [roles and access](docs/architecture/roles.md).

![Alumni list as a student caller, with Not permitted marks](docs/img/alumni-list-masked.png)

## 3. Architecture

```mermaid
flowchart LR
    PEOPLE["People<br/>student caller, gift officer,<br/>data steward, director"]
    WEB["Web app"]
    AUTH["Sign-in and permission check<br/>signed token, deny by default"]

    subgraph API["FastAPI service"]
        direction TB
        ASK["Ask agent<br/>LangGraph"]
        TOOLS["Read-only tools<br/>fixed list"]
        RAG["Cited policy search<br/>role-filtered"]
        DEDUPE["Duplicate review<br/>matcher and human approval"]
        GW["Model gateway<br/>retries, spend cap"]
        ASK --> TOOLS
        ASK --> RAG
        ASK --> GW
    end

    LLM["Model provider<br/>Groq, xAI or Anthropic"]
    DB[("PostgreSQL + pgvector<br/>row-level security, column masking,<br/>audit log")]

    PEOPLE --> WEB --> AUTH --> API
    GW --> LLM
    TOOLS --> DB
    RAG --> DB
    DEDUPE --> DB

    classDef people fill:#eef2f7,stroke:#9aa7b8,color:#1b2a41
    classDef app fill:#e6eefb,stroke:#00356b,color:#00356b
    classDef data fill:#e9f6ec,stroke:#2e7d32,color:#1b4d1f
    classDef ext fill:#fff4e0,stroke:#c77700,color:#5a3600
    class PEOPLE people
    class WEB,AUTH,ASK,TOOLS,RAG,DEDUPE,GW app
    class DB data
    class LLM ext
```

Read it left to right: a person signs in, the API checks their role, and every path to the data ends at Postgres, which applies the rules again. Nothing in the diagram can write an alumni record. More: [architecture overview](docs/architecture/overview.md), [how cited answers work](docs/rag.md).

## 4. Duplicate Cleanup

A rule-based matcher suggests pairs with reasons. A second person approves or rejects, and approval only records the decision. On my synthetic data it found 250 of 250 planted pairs (precision 1.000 on the data it was tuned on, 0.984 on a second seed; [details](docs/decisions/0018-rule-based-duplicate-matcher.md)).

![Duplicate suggestions screen](docs/img/duplicates.png)

## 5. How I Work

- **Small pull requests**, one at a time, each reviewed before the next.
- **A decision note for each real trade-off**: [28 notes](docs/decisions/README.md).
- **Tests and CI**, including security tests that try to break the permissions.
- **Measured results only.** If it is not measured, the docs say so.
- **Honest limits**, written down ([see below](#7-limitations)).

Concept notes in plain words: [what I learned](docs/learning/README.md).

## 6. Phases, Tech Stack, Deployment

| Phase | What gets built | Status | Read more |
|---|---|---|---|
| 0 | Repo setup, Docker Compose, CI | ✅ | [decision 0004](docs/decisions/0004-minimal-ci.md) |
| 1 | Schema, synthetic data, golden question set | ✅ | [data](data/README.md) |
| 2 | Roles, row-level security, read-only tools, audit log | ✅ | [security](docs/security.md) |
| 3 | Model gateway, local embeddings, cited retrieval | ✅ | [RAG](docs/rag.md) |
| 4 | LangGraph Ask agent and `POST /ask` | ✅ | [decision 0015](docs/decisions/0015-ask-agent-graph.md) |
| 5 | Duplicate matcher, proposals, human approval | ✅ | [decision 0018](docs/decisions/0018-rule-based-duplicate-matcher.md) |
| 6 | Automated evals and a CI quality gate | ⬜ Planned | [evals](evals/README.md) |
| 7 | Web app and deployment | 🟡 Running, private; monitoring planned | [deploy-aws.md](docs/deploy-aws.md) |

| Area | Technologies |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy, Alembic |
| Database | PostgreSQL with pgvector, row-level security |
| AI | LangGraph, a model gateway over Groq, xAI or Anthropic, local BGE embeddings |
| Front end | Plain HTML and JavaScript |
| Delivery | Docker Compose, Caddy (HTTPS), GitHub Actions, ruff, pytest |

**Deployment:** the demo runs on one AWS EC2 server using Docker Compose. Caddy is the only open door and provides HTTPS, and the database and backend are not reachable from outside. It is served at `trustdesk.duckdns.org` and needs a shared access code. Step-by-step runbook: [deploy-aws.md](docs/deploy-aws.md).

## 7. Limitations

- Shown on synthetic data only, not tried on real advancement data.
- The Ask agent makes one tool call per question, and its behaviour with a real model is not yet measured.
- The "I don't know" thresholds were tuned on the same questions they are scored on.
- The matcher is scored on my own generated data, which is easier than real data.
- One server, no backups, and rate limits that reset on restart.

Full list: [docs/limitations.md](docs/limitations.md).

## 8. Quick Start

Needs Python 3.12+ and Docker Desktop (Windows PowerShell, from the repo folder).

```powershell
copy .env.example .env          # set a long random TRUSTDESK_JWT_SECRET
docker compose --env-file .env -f docker/compose.yml up --build -d
alembic -c src/backend/db/alembic.ini upgrade head
python -m data.generators --load
```

Open http://localhost:8000/app/ and pick a person. The Ask panel needs a model provider in `.env`. Run `ruff check .` and `pytest` to test. More: [manual testing](docs/manual-testing.md), [inspect the database](docs/inspect-database.md), [current status](docs/STATUS.md).

## 9. Learn More

| Topic | Where |
|---|---|
| How cited answers work | [docs/rag.md](docs/rag.md) |
| Why it is built this way | [docs/decisions](docs/decisions/README.md) |
| Security and privacy | [docs/security.md](docs/security.md) |
| Concepts in plain words | [docs/learning](docs/learning/README.md) |
| Repository layout | [src/backend/README.md](src/backend/README.md), [docs/README.md](docs/README.md) |

---

**Developed by Yogananda Manjunath**  
MS in Data Science | University of New Haven
