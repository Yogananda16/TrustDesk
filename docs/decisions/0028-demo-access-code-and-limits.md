# 0028: A shared access code for the public demo, with simple limits

- **Status:** Accepted
- **Date:** 2026-12-21
- **Phase:** 7 (deployment)

## The problem

The pick-a-person sign-in exists only in `local` (decision 0021), so the deployed
site had no way in. The demo is meant for a few invited people, and the Ask page
spends a free model allowance that strangers should not be able to use up.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Who can sign in | Outside `local`, a visitor types a shared code from `TRUSTDESK_DEMO_ACCESS_CODE`, then picks one of the same four people. No code set (or one under 10 characters) means nobody can sign in | Enough for a handful of invited visitors. The code lives only in the server's `.env`. | Real accounts or an identity provider: more work than a short demo needs. |
| Where the code is checked | On the people list and again on every sign-in | A token cannot be had by skipping the first step. | Checking only when the list is shown. |
| What the code changes | Nothing after sign-in | The token's role and Postgres row-level security still decide what each person reads. | |
| Guessing | 10 tries per address per 15 minutes; constant-time compare | A 10+ character random code cannot be guessed at that rate. | A global lockout, which one visitor could use to lock everyone out. |
| Ask | 6 questions a minute per address, refused before any model call | Stops one tab from spending the day's allowance. | Per person: every visitor shares the same four people. |
| Daily cap | 200 model requests per UTC day for the whole server, retries counted | Keeps the free plan's daily allowance and the bill known, whoever asks. | Per-visitor quotas. |
| Storage | In memory in the app process | One server, one process. No Redis to run. | Redis or the database. |

## What this costs

- Anyone with the code can share it. Changing it in `.env` and restarting ends that.
- A restart resets the counters, so the daily cap is "per day since the last restart" at worst.
- More than one process or server would each keep their own counters.

## Risks

- Behind the proxy, limits need the visitor's address. `docker/compose.prod.yml` sets `FORWARDED_ALLOW_IPS` so uvicorn trusts Caddy's `X-Forwarded-For`; without it every visitor would share one limit.
