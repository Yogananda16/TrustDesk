# 0016: `POST /ask` returns an answer and its evidence, not the agent's internals

- **Status:** Accepted
- **Date:** 2026-12-20
- **Phase:** 4

## The problem

The Ask agent (decision 0015) was reachable only from a script. Staff screens need it over HTTP, without the endpoint becoming a second place where access is decided, or a way to learn what a role is not allowed to see.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Access | Any signed-in role may ask. The role comes only from the token | Retrieval, the tool runner and row-level security already decide what each role reads. A second rule here could drift from them. | A separate `ask` permission. |
| Response | Built field by field: status, route, answer, citations, successful tool calls, audit ids | The internal reason, graph steps and refused calls would tell a caller which tools exist and why they were stopped. | Returning the agent's result object as it is. |
| Status codes | Refusal, "I don't know", model outage and spend cap are 200 with a `status` field. 401, 422 and 503 are for bad tokens, bad input and a server that is not set up | The agent already turns each of these into a reply the caller can read. | 503 or 429 for outage and spend cap. |
| Spend cap | A fresh budget per request | One question cannot run up an unbounded bill. | A shared budget, which one caller could use up for everyone. |
| Model setup | The gateway is built on first use | A missing API key should not take down `/health` or the tool endpoints. | Building it at startup. |

## What this costs

- **No audit id for a refused lookup.** The refusal is in the audit log, but the agent does not carry its id back.
- **No audit id for document answers,** because retrieval is not audited.
- **Monitoring cannot count outages by status code;** it has to read logs or the response body.

## Risks

- **No rate limit.** The cap is per question, so a signed-in caller can still spend by asking many times.
