# Architecture Overview

> **Status: planned.** Nothing on this page is built yet. Each section is updated with what was really built when its phase ships.

## The big picture

```
Staff user
   │
   ▼
Frontend (chat + approval screen)          src/frontend
   │
   ▼
FastAPI backend                            src/backend/api
   ├── auth: who is asking, which role      src/backend/auth
   ├── guardrails: input/output checks      src/backend/guardrails
   ├── Ask agent (LangGraph)                src/backend/agents
   │     ├── read-only MCP tools            src/backend/tools_mcp
   │     ├── role-filtered RAG              src/backend/rag
   │     └── model calls via one gateway    src/backend/llm_gateway
   └── dedupe agent → human approval queue  src/backend/agents
   │
   ▼
Postgres + pgvector (row-level security)   src/backend/db
```

## How a question is answered (planned)

1. The user signs in and gets a role.
2. They ask a question in the chat.
3. Guardrails check the input.
4. The Ask agent decides whether to look something up (MCP tool), search documents (RAG), or both.
5. Every lookup runs as the user's role, so the database only returns rows that role may see.
6. The model writes an answer using only what was returned, with source chips. If nothing relevant came back, it says it doesn't know.
7. The answer, sources, cost, and timing are traced in Langfuse.

## How a data change happens (planned)

The assistant never writes to the database directly. The dedupe agent proposes a merge with its reasons, and a person with the data steward role approves or rejects it. Every decision is logged.

See also: [roles.md](roles.md), [deployment.md](deployment.md), and [decisions](../decisions/).
