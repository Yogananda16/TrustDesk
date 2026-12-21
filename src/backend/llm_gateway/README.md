# src/backend/llm_gateway/

The one place every model call goes through. Nothing else in the codebase talks
to a model provider directly.

- `gateway.py`: timeout, retry with backoff, spend cap, one log line per call.
- `providers.py`: Claude, Groq, xAI Grok, and a fake model for tests.
- `budget.py`: a hard token and dollar cap for one run.
- `pricing.py`: price table used for the cap and the cost log.

Keys come only from environment variables (`ANTHROPIC_API_KEY`, `GROQ_API_KEY`,
`XAI_API_KEY` or `GROK_API_KEY`). Choose the provider with
`TRUSTDESK_LLM_PROVIDER` (`fake`, `anthropic`, `groq`, `xai`).
Decisions: `docs/decisions/0012-model-wrapper.md`, `0023-xai-grok-provider.md`, `0024-groq-free-tier-and-rate-limits.md`.
