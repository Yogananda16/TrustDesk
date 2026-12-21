# Decision notes

One short note per important decision: the problem, the options, the choice, what it costs and the risks. Numbered in the order I made them.

| # | Decision | In one line |
|---|---|---|
| [0001](0001-postgres-pgvector-fastapi-docker-compose.md) | Postgres + pgvector, FastAPI, Docker Compose | One database for rows and vectors |
| [0002](0002-python-project-setup.md) | Python project setup | `pyproject.toml`, `src` layout, ruff |
| [0003](0003-docker-compose-local-stack.md) | Docker local stack | Non-root user, localhost-only ports, no committed passwords |
| [0004](0004-minimal-ci.md) | Minimal CI | Lint, tests, Docker build, caching |
| [0005](0005-database-schema-and-migrations.md) | Schema and migrations | Rules enforced in the database |
| [0006](0006-synthetic-data-generator.md) | Synthetic data generator | Seeded, with planted duplicates and a separate answer key |
| [0007](0007-policy-documents-and-tiers.md) | Policy documents and tiers | Real public sources, split into access tiers |
| [0008](0008-golden-question-set.md) | Golden question set | 100 questions computed from the data and checked with SQL |
| [0009](0009-roles-and-signed-tokens.md) | Roles and signed tokens | Deny by default; admins cannot read gifts; nothing may write |
| [0010](0010-row-level-security-and-masking.md) | Row-level security and masking | The same rules enforced again inside Postgres |
| [0011](0011-read-only-tools-and-audit-log.md) | Read-only tools and audit log | Fixed tools instead of free-form SQL; every call logged |
| [0012](0012-model-wrapper.md) | Model wrapper | One path for every model call: retries, spend cap, fake model for tests |
| [0013](0013-chunks-and-local-embeddings.md) | Chunks and local embeddings | Citable chunks; the role filter runs inside Postgres |
| [0014](0014-role-filtered-retrieval-and-abstaining.md) | Role-filtered retrieval and abstaining | Citations must match a shown chunk; abstain rule scored on the golden set |
| [0015](0015-ask-agent-graph.md) | Ask agent graph | Short fixed graph: one tool call, only the caller's tools shown |
| [0016](0016-ask-endpoint.md) | `POST /ask` | Returns the answer and its evidence, not the agent's internals |
| [0017](0017-bge-local-embedder.md) | BGE local embedder | Small learned model replaces word hashing; old and new compared |
| [0018](0018-rule-based-duplicate-matcher.md) | Rule-based duplicate matcher | Named points per piece of evidence, so every proposal has reasons |
| [0019](0019-duplicate-proposals-table.md) | Duplicate proposals table | Decided by a second person; stale records cannot be approved |
| [0020](0020-duplicate-review-api.md) | Duplicate review API | List, detail, propose, decide |
| [0021](0021-web-pages-and-dev-sign-in.md) | Plain web pages and dev sign-in | Served by the backend; role picker is local-only |
| [0022](0022-director-role.md) | Director role | Reads everything, changes nothing |
| [0023](0023-xai-grok-provider.md) | xAI Grok provider | Optional second model provider |
| [0024](0024-groq-free-tier-and-rate-limits.md) | Groq free tier and rate limits | Demo model; a busy model gets a clear message |
| [0025](0025-donor-details-and-office-api.md) | Donor details and office API | Read-only endpoints for the new pages |
| [0026](0026-office-style-front-end.md) | Office-style front end | One page, no build step |
| [0027](0027-count-tools-and-reply-kinds.md) | Count tools and reply kinds | Red cross only for a real permission refusal; checked examples |
| [0028](0028-demo-access-code-and-limits.md) | Demo access code and limits | Shared code, sign-in and Ask rate limits, daily model cap |
