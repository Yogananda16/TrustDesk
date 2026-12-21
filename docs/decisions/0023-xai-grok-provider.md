# 0023: xAI Grok as a model provider

- **Status:** Accepted
- **Date:** 2026-12-21
- **Phase:** 7 (front end and demo)

## The problem

The Ask page needs a real model to show anything beyond "no model connected".
A Grok key was available; the gateway knew only Claude, Groq and the fake model.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| API | xAI's chat-completions endpoint, through the same code as Groq (a shared `OpenAIChatProvider`) | Same request and response shape as Groq, so one small subclass, no new dependency. | xAI's Responses API, which their docs now recommend; it has a different shape and would need its own parser. |
| Host | `https://api.grok.com/v1` by default, changeable with `TRUSTDESK_XAI_BASE_URL` | That is the inference host xAI's API reference lists today. The setting allows switching back to `api.x.ai` without a code change. | Hard-coding the URL. |
| Key name | `XAI_API_KEY`, xAI's own name; `GROK_API_KEY` accepted as well | People guess either name. If both are set, `XAI_API_KEY` wins. | One name only, and a confusing "not set" error. |
| Suggested model | `grok-4.20-0309-non-reasoning` | Lowest listed price ($1.25 in, $2.50 out per million tokens), and no hidden reasoning tokens to eat the per-question cap. | `grok-4.7`, at $2 / $6. |
| Prices | Grok rows in `pricing.py` taken from xAI's models page on 2026-12-21 | The cap and cost log should use real numbers. Claude and Groq rows remain unverified estimates and say so. | Leaving Grok to the high default price. |
| Default | Still the fake model | No key, no network, nothing in CI calls out. | |
| Docker | `docker/compose.yml` now passes the model settings and keys from `.env` to the backend | Without this the container always used the fake model. | |

Sources: [Chat Completions](https://docs.x.ai/developers/model-capabilities/legacy/chat-completions) (endpoint, `Authorization: Bearer $XAI_API_KEY`, usage fields), [REST API reference](https://docs.x.ai/developers/api-reference) (inference host), [Models and pricing](https://docs.x.ai/developers/models.md). The docs.x.ai pages now redirect to docs.grok.com.

## What this costs

- xAI marks chat completions as deprecated. It works today; when it is removed, the provider moves to the Responses API.
- Tests use a mocked HTTP transport only. The first real call is made by hand.
- How well Grok picks tools and words answers for the Ask agent is unmeasured, as for every real model (Phase 6 evaluations).

## Risks

- Synthetic alumni data is sent to xAI when the Ask agent uses it. Nothing real is in the data, but a real deployment would need a data agreement with whichever provider it uses.
