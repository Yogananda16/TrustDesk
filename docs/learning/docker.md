# Docker and Docker Compose

**What it is:** Docker packages an app with everything it needs into an image. Compose starts several containers (here the backend and Postgres) from one file.

**Why here:** anyone can run the same stack with one command, on Windows, in CI, and later on AWS.

**How it works**
- The `Dockerfile` builds the backend image and runs it as a non-root user.
- `docker/compose.yml` starts Postgres (pgvector image) and the backend.
- A health check on each service lets the backend wait until the database is ready.
- A named volume keeps the database data between restarts.

**A surprise:** the compose file lives in `docker/`, so Compose does not find the `.env` in the repo root on its own. Passing `--env-file .env` fixes it. Also, `init.sql` runs only the first time the volume is created.

**Interview question:** *Why run the container as a non-root user?*
If the app is ever compromised, the attacker is not an admin inside the container, which limits the damage.
