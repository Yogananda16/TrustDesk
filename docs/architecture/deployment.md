# Deployment Plan

> **Status: planned (Phase 7).** Real steps, costs, and screenshots get added when the deploy is done.

- **Where:** one small AWS EC2 instance running Docker Compose (backend, frontend, Postgres + pgvector).
- **Who can see it:** private and invite-only, not a public demo.
- **Secrets:** kept in environment variables on the server, never in the repo.
- **Monitoring:** health checks, Langfuse tracing, and basic alerts.
- **Cost:** measured and written here once it's running.

Files for this live in `deployment/aws/`, `deployment/monitoring/`, and `docker/`.
