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
| Model | `llama-3.3-70b-versatile` | A production model on Groq, and not a reasoning model. The router asks for at most 50 tokens of JSON; a reasoning model such as `openai/gpt-oss-120b` can spend those on hidden reasoning and return nothing. | `openai/gpt-oss-120b`: stronger, but needs the token limits raised first. |
| 429 handling | A `RateLimited` error carries Groq's `retry-after` (seconds). The gateway waits for it when it is 10 seconds or less, else gives up at once; after the normal retries it raises `ModelBusy` | A person is waiting on the page: a short wait is fine, a minute is not. | Waiting as long as Groq asks. |
| What the person sees | `/ask` still answers 200 with status `error` and "The assistant is busy right now (the model provider's rate limit). Please try again in a moment." No status code, provider text or trace reaches the page | A rate limit is expected on a free tier, so it gets its own plain reply, distinct from an outage. | A 429 or 503 from `/ask`. |
| Prices | Free tier priced at 0. Groq lists no public price for the Llama models; the gpt-oss rows are Groq's published prices | The spend cap still limits tokens per question. | |

Sources: [OpenAI compatibility](https://console.groq.com/docs/openai) (base URL, unsupported fields), [Rate limits](https://console.groq.com/docs/rate-limits.md) (429 and `retry-after`), [Models](https://console.groq.com/docs/models.md) (production list, prices).

## What this costs

- Groq's rate-limit page publishes a summary only, and does not list the Llama models; the real numbers are on each account's limits page in the Groq console. A demo with several people asking at once may see the busy reply.
- Real-model routing and answer quality are still unmeasured (Phase 6).

## Risks

- Synthetic data only is sent to Groq. A real deployment would need a data agreement with the provider and a paid tier.
