# src/backend/agents/

LangGraph agents.

- `ask.py` - the Ask agent: routes a question to the policy documents (Phase 3 retrieval) or to one read-only tool (Phase 2), then writes a cited answer. Every tool call goes through `call_tool`. Decision: [0015](../../../docs/decisions/0015-ask-agent-graph.md).

The dedupe agent with human approval lands here in Phase 5.
