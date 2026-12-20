# 0003: Docker Compose local stack

- **Status:** Accepted
- **Date:** 2026-12-20
- **Phase:** 0

## The problem

The backend needs a database next to it, and anyone (including me on another machine, or a reviewer) should be able to start the whole thing with one command and get the same result.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Local runner | Docker Compose, file at `docker/compose.yml` | One file starts both services with the same versions everywhere. Lives in `docker/` to match the folder structure. | Installing Postgres directly on Windows: version drift and "works on my machine". |
| Database image | `pgvector/pgvector:pg17` | Official Postgres plus the pgvector extension, so records and embeddings share one database (see 0001). | Plain `postgres` plus building the extension ourselves: more work, no benefit. |
| Backend image | `python:3.12-slim`, dependencies installed from `pyproject.toml` | Small, and there is one dependency list, not two. | A `requirements.txt` copy: two lists that drift apart. |
| Container user | Non-root user (`trustdesk`, uid 10001) | If the app is ever compromised, it is not admin inside the container. Cheap to do now, annoying to retrofit. | Default root user. |
| Credentials | Env vars from a git-ignored `.env`; Compose refuses to start if they are missing (`${VAR:?...}`) | No password is hard-coded in any committed file, and a missing `.env` fails loudly instead of using a weak default. | Defaults in the Compose file: convenient, but a default password is a real password. |
| Ports | Bound to `127.0.0.1` only | Postgres and the API are reachable from this computer, not from the network. | `5432:5432` (all interfaces): exposes the database on any network the laptop joins. |
| Startup order | `depends_on` with `service_healthy`; Postgres uses `pg_isready`, the backend calls `/health` | The backend does not start until the database accepts connections, and both report healthy status. | Plain `depends_on` or sleep loops: starts too early or waits blindly. |
| Data | Named volume `pgdata` | Data survives restarts; `down -v` wipes it on purpose. | Bind-mounting a Windows folder: slower and has permission quirks. |
| pgvector setup | `init.sql` runs `CREATE EXTENSION vector` on first start | Proves pgvector is really available now. Creates no tables. Schema management will come from migrations later. | Waiting until Phase 1: the first schema change would then also be the first time anyone finds out pgvector is broken. |

## What I checked

I started the stack on a Linux machine. Postgres and the backend both reported healthy, the backend started only after the database was healthy, `/health` returned `{"status":"ok"}`, the `vector` extension was present, and the backend ran as a non-root user. I did not test on Windows Docker Desktop. The first run there is the real test of the README commands.

## What this costs

- First start is slow (image downloads).
- Docker Desktop on Windows needs WSL2 and some memory.
- The image is rebuilt whenever code changes, because the app is copied in rather than mounted. Live reload for development is a later improvement, and plain `uvicorn --reload` still works without Docker.

## Risks

- **Init script runs only once.** If the volume already exists, changes to `init.sql` do nothing until `down -v`. Fine for now; migrations take over later.
- **Image tag `pg17` is a moving tag** (minor releases). Pin to an exact version before the AWS deploy.
- **Placeholder password in `.env.example`.** It is local-only, but it must never be reused on a deployed server. Phase 7 uses real secret storage.
