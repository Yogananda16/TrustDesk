# 0012: One wrapper for every model call

- **Status:** Accepted
- **Date:** 2026-12-20
- **Phase:** 3

## The problem

Model calls fail, hang, cost money, and need keys. If each part of the app calls a provider on its own, each one needs its own retry logic, its own idea of a spend limit, and its own place to leak a key or a prompt into a log. Tests also must never call a paid API.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Where calls go | Only through `Gateway.complete()` in `src/backend/llm_gateway/` | Timeouts, retries, caps and logging exist once, so no call can skip them. | Each feature calls a provider SDK directly. |
| Provider choice | Config: `TRUSTDESK_LLM_PROVIDER` = `fake`, `anthropic` or `groq` | Claude is the default for quality; Groq's free tier is there for cheap development. Switching needs no code change. | Hard-coding one provider. |
| How providers are called | Plain `httpx` against each HTTP API | One dependency already in the project, easy to fake with a mock transport, and the two request shapes are small. | Each vendor's SDK: more dependencies, harder to test offline. |
| Retries | Up to 3 retries with exponential backoff and a little random jitter, only for timeouts, dropped connections, 429 and 5xx | Those usually pass on a second try. A bad key or bad request (other 4xx) will fail every time, so it stops at once. | Retry everything: wastes time and hides real mistakes. |
| Spend cap | A `RunBudget` per run (default 20,000 tokens and $0.25). It is checked before each call using the call's own `max_tokens`, and updated after | The call is refused before money is spent, so one run cannot loop its way into a large bill. | Checking only after the call. |
| Prices | A small table in `pricing.py`; a model not in the table is charged a high default | A forgotten entry makes the cap trip early rather than late. | Fetching prices live: another thing to fail. |
| Logging | One line per call: provider, model, tokens, cost, latency, attempts. Never the prompt or the answer | Prompts may carry data a role was allowed to see; logs have no row-level security. Error text keeps only the HTTP status. | Logging the full request for debugging. |
| Keys | Read only from `ANTHROPIC_API_KEY` / `GROQ_API_KEY`, held as `SecretStr` so they do not appear in `repr` | Nothing secret can be committed or printed by accident. | Keys in a config file. |
| Tests and CI | A `FakeProvider` (the default provider) and `httpx.MockTransport` for the real ones | No test touches the network or needs a key. | Mocking inside each test. |

## What this costs

- Prices in `pricing.py` are estimates that have not been checked against the providers' price pages yet; check and edit them by hand, and again whenever prices change.
- Token counts from the fake model are a word count, so budget tests are realistic in shape, not in number.
- No streaming and no tool-calling yet; the Phase 4 agent will need both, and will add them here.

## Risks

- **Concurrent runs:** a `RunBudget` is plain Python state, not thread-safe. It is meant to be created per request.
- **Provider API changes:** the two request shapes are written from the public docs and tested only against mocks here. The first real call (see manual testing) is the real check.
