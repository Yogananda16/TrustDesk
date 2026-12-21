# 0027: Counting tools, reply kinds, and a checked list of examples

- **Status:** Accepted
- **Date:** 2026-12-21
- **Phase:** 7 (front end and demo)

## The problem

"How many alumni are assigned to me?" is a green example for a gift officer,
but it came back with the red "Not permitted". There was no counting tool, so
the model declined, the decline was stored as `refused`, and the page showed a
red cross for every refusal. A permission refusal, a question the assistant
could not work out, and a model outage all looked alike. Nothing checked that
the examples on the page still behave as labelled.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Counting | Three read-only tools: `count_alumni` (year, school, "assigned to me"), `count_donors` (donors, prospects, lifetime giving, open pledges), `count_pending_duplicates` | Counts come from Postgres under row-level security, so an officer counts only their portfolio. Exact, small, cheap. | Listing up to 50 rows and letting the model count them. |
| Who may count | Each tool needs the same permission as the matching list tool (basic details, gifts, proposing merges) | A count still tells you something; no new access to explain. | Counts open to everyone. |
| Routes | Router adds `change` for merge, delete, send and export requests; the reply says the assistant is read-only | "Merge these" is not a permission problem, it is out of the assistant's job. | Treating it as "no tool". |
| No tool fits | The model names the kind of data it needed (`gifts`, `contact`, ...). If the role lacks that permission: refused, `role:<kind>`. Otherwise: no answer, "try rephrasing" | Only a real permission gap earns the red cross. | Always refusing. |
| Policy tiers | When retrieval is weak, search again as a role that reads every tier. If that finds a confident match in a tier the caller cannot read, say only the tier name ("HR-only policy") | The caller learns why, not what. No text, title or citation from the restricted chunk leaves the function. | Saying "not found", which reads as a bug. |
| Reply kinds | `/ask` adds `kind`: answered, not_permitted, read_only, not_found, unclear, busy, allowance_used, model_setup, too_big, unavailable. The page switches on it | One place decides the label; the page no longer guesses from status. | Parsing reason strings in JavaScript. |
| Examples | One file, `web/static/examples.json`, read by the page and by `scripts/check_examples.py` | The checked list and the shown list cannot drift. | Examples hard-coded in the page. |
| Checking | The script signs in as each test person and asks every example. `--offline` uses a keyword stand-in model and a database, so CI runs it as a test | CI proves tools, permissions and labels; the real model is checked by hand. | Checking only by hand. |

## What this costs

- The tier probe is a second retrieval on weak answers only.
- The stand-in model proves the plumbing, not the real model's routing.
  Real-model results depend on Groq's free plan (about 100 requests a day).

## Risk

- The tier probe tells a caller that a restricted policy on the topic exists.
  That is the intended trade: the tier name, never its content.
- The model may still pick the wrong route or tool; the script makes that
  visible rather than preventing it.
