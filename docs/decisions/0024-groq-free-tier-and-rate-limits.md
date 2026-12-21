# 0024: Groq's free tier as the demo model, and rate limits as an answer

- **Status:** Accepted
- **Date:** 2026-12-21
- **Phase:** 7 (front end and demo)

## The problem

The demo key is a Groq key. Groq's free tier costs nothing but caps requests and
tokens per minute and per day, and one question to the Ask agent makes up to
three model calls (route, pick a tool, write the answer). Hitting the cap used to
end in the generic "unavailable" reply, which reads like a broken app.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Provider | The existing `groq` provider, unchanged: `https://api.groq.com/openai/v1/chat/completions` | Groq documents this as its OpenAI-compatible base URL; the request uses none of the fields Groq rejects (`logprobs`, `logit_bias`, `n` > 1, `messages[].name`). | |
| Model | `openai/gpt-oss-20b` | The Llama models are now an Enterprise tier on Groq; a free key got HTTP 404 for `llama-3.3-70b-versatile` in the first real run. The two gpt-oss models are the production models a developer-plan key can use. | `openai/gpt-oss-120b`: stronger, same free limits; worth trying once answers are measured. |
| Reasoning | For `openai/gpt-oss*` on Groq: `reasoning_effort: low`, `include_reasoning: false`, and 512 extra output tokens | These models reason before answering, and reasoning counts as output. The router allows a 50-token reply, which reasoning alone could use up. | Raising every limit in the agent. |
| Setup errors | 401, 403 and 404 raise `SetupError`; the log line carries the provider's short error code (for example `model_not_found`), never the message or the key; the page says the model settings need checking | A wrong model name looked like an outage. The code alone makes the next diagnosis obvious; the message can echo input back. | Logging the response body. |
| 429 handling | A `RateLimited` error carries Groq's `retry-after` (seconds). The gateway waits for it when it is 10 seconds or less, else gives up at once; after the normal retries it raises `ModelBusy` | A person is waiting on the page: a short wait is fine, a minute is not. | Waiting as long as Groq asks. |
| What the person sees | `/ask` still answers 200 with status `error` and "The assistant is busy right now (the model provider's rate limit). Please try again in a moment." No status code, provider text or trace reaches the page | A rate limit is expected on a free tier, so it gets its own plain reply, distinct from an outage. | A 429 or 503 from `/ask`. |
| Prices | The gpt-oss rows are Groq's published paid prices, so the cost log shows what a paid plan would charge | The spend cap still limits tokens per question. | |

### Update, after the first real runs

| Decision | Choice | Why |
|---|---|---|
| Which limit ran out | A 429 carries Groq's error code and the `x-ratelimit-remaining-*` / `x-ratelimit-reset-*` values into the log line | "Busy" alone did not say whether the per-minute tokens or the daily requests were spent. |
| Daily allowance | Remaining requests of 0, or a Retry-After over a minute, ends at once in `ModelOutOfAllowance`, with its own reply ("used up its allowance for now") | Waiting a moment cannot help, so the page should not say it will. |
| Per-minute limit | The gateway waits out a Retry-After of up to 20 seconds, at most 30 seconds in total per call, then says "busy" | Groq's per-minute token window usually clears in that time. |
| Smaller requests | The tool picker sees compact tool hints instead of the indented JSON schema; tool rows are compact with empty fields left out; output limits lowered (tool picker 200, writer 400, policy answer 400 instead of 1,024; reasoning headroom 384) | Measured with a counting fake model: a data question went from about 4,800 to 3,200 reserved tokens (prompt plus output limits), a policy question from about 2,700 to 1,800, against an 8,000-token minute. |
| What the page shows | The assistant panel shows the server's own error reply instead of one fixed "short break" line | Each failure already had a plain, safe reason; the page was hiding it. |

Sources: [OpenAI compatibility](https://console.groq.com/docs/openai) (base URL, unsupported fields), [Rate limits](https://console.groq.com/docs/rate-limits.md) (429 and `retry-after`), [Models](https://console.groq.com/docs/models.md) (production list, prices).

## What this costs

- Groq's developer plan lists 10 requests a minute, 100 a day and 8,000 tokens a minute for the gpt-oss models. One question is up to three calls, so about 30 questions a day. The real numbers are on each account's limits page in the Groq console. A demo with several people asking at once will see the busy reply.
- Real-model routing and answer quality are still unmeasured (Phase 6).

## Risks

- Synthetic data only is sent to Groq. A real deployment would need a data agreement with the provider and a paid tier.
