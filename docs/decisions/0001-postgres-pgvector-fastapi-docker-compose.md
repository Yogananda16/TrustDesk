# 0001: Postgres + pgvector, FastAPI, and Docker Compose

- **Status:** Accepted
- **Date:** 2026-12-20
- **Phase:** 0

## The problem

TrustDesk needs three basic building blocks before anything else:

1. A place to store records (alumni, gifts), documents (policies), and embeddings (number lists that let us search by meaning).
2. A web API that the chat UI, tests, and AI agent all talk to.
3. A way to run everything the same way on a Windows laptop, in CI, and later on AWS.

The choice has to be cheap, easy to learn, and believable to a university IT team.

## Database

**Options considered**

| Option | Good | Bad |
|---|---|---|
| Postgres + pgvector | One database for records *and* vectors. Row-level security built in. Free. Widely used in universities. | Vector search is slower than specialist tools at huge scale (millions of vectors). |
| Postgres + separate vector DB (Pinecone, Qdrant) | Very fast vector search. | Two systems to secure and keep in sync. Role rules would have to be copied into both. Pinecone costs money. |
| SQLite | Zero setup. | No row-level security, weak for many users at once, not what a real office would run. |

**Choice:** Postgres with the pgvector extension.

**Why:** The core promise of TrustDesk is "you only see what your role allows." If records and vectors live in the same database, one set of row-level security rules protects both. A second vector store would be a second place for data to leak. Our data is small (thousands of synthetic records), so pgvector is more than fast enough.

## API framework

**Options considered**

| Option | Good | Bad |
|---|---|---|
| FastAPI | Fast to write, automatic API docs at `/docs`, type checking of inputs, async support for model calls. The default in most AI/LLM Python projects. | Fewer built-in features than Django (no admin panel, no built-in auth). |
| Django | Batteries included (admin, auth, ORM). | Heavier, more to learn, slower to iterate for an API-only service. |
| Flask | Simple and well known. | No built-in validation or async; we'd add those by hand. |

**Choice:** FastAPI.

**Why:** TrustDesk is an API first, and most of its work is waiting on model and database calls, which async handles well. Input validation through Pydantic also gives us a first safety layer for free.

## Running it

**Options considered**

| Option | Good | Bad |
|---|---|---|
| Docker Compose | One file starts the app and database. Same setup on Windows, CI, and an AWS EC2 box. | Needs Docker Desktop on Windows. Not built for large-scale production. |
| Install Postgres directly on the laptop | No Docker needed. | "Works on my machine" problems; different versions on each machine. |
| Kubernetes | Production-grade scaling. | Far too much for one person and a demo. |

**Choice:** Docker Compose.

**Why:** It gives a reproducible setup with one command, and the same file can run the private demo on a single EC2 instance in Phase 7.

## Cost

- Everything here is free and open source.
- Running locally costs nothing. On AWS (Phase 7), a small EC2 instance runs both containers; we'll measure the real monthly cost then.

## Risks and what we'd do

- **pgvector gets slow at large scale.** Not a concern at our size. If it were, add an HNSW index first, and only then consider a separate vector store.
- **Docker Desktop issues on Windows** (WSL2, memory). The README also shows how to run the API without Docker for quick work.
- **Compose is not a full production platform.** Fine for a private, invite-only demo. A real deployment might move to a managed service like AWS RDS + ECS; this decision would be revisited then.
