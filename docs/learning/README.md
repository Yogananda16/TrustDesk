# What I Learned

Short notes on the tools used in TrustDesk, written as I build. Each note has the same shape: what it is, why it is here, how it works, and one surprise. New notes are added in the same pull request as the feature they explain.

| Area | Notes |
|---|---|
| Setup | [Docker](docker.md), [CI/CD and linting](ci-cd-and-lint.md), [SQLAlchemy, Alembic and psycopg](sqlalchemy-alembic-psycopg.md) |
| Access control | [Roles, permissions and signed tokens](roles-and-tokens.md), [Row-level security and masking](row-level-security.md), [Separation of duties](separation-of-duties.md), [Web pages that hold no secrets](web-pages-and-tokens.md) |
| The assistant | [Model gateway](model-gateway.md), [Chunks and embeddings](embeddings-and-chunks.md), [Retrieval, citations and "I don't know"](retrieval-and-abstaining.md), [Tool calling and an audit log](tool-calling-and-audit.md), [Agents and LangGraph](agents-and-langgraph.md) |
| Duplicate cleanup | [Duplicate matching](duplicate-matching.md), [Human approval: a second person and a stale check](human-approval.md) |
| Working practice | [Working with an AI coding tool: cost and context](cost-and-context.md), [Glossary](glossary.md) |
