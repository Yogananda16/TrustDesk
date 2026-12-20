# docker/

Docker files for running TrustDesk locally.

- `Dockerfile` builds the backend image (runs as a non-root user).
- `compose.yml` starts the backend and Postgres with pgvector.
- `postgres/init.sql` turns on the pgvector extension the first time the database is created.

Run commands are in the main [README](../README.md#run-with-docker-backend--postgres-with-pgvector). A frontend image is added when the frontend exists.
