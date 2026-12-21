# Status

Last updated: 2026-12-21 (README rewrite; screenshots in docs/img/). Update this after each task.

## Done

- Phases 0-2: setup and CI, schema and synthetic data, roles, row-level
  security, read-only tools with an audit log.
- Phase 3: model gateway, chunking and embeddings, role-filtered retrieval
  with citations and abstaining (decisions 0012-0014, [rag.md](rag.md)).
- Phase 4, first part: the Ask agent as a fixed LangGraph graph
  (PR #20, decision 0015), usable through `scripts/ask_agent.py`.
- Phase 4: `POST /ask` (decision 0016).
- Embedder upgrade: local BGE model, migration 0005 (decision 0017). After
  upgrading a database, run `python -m backend.rag.ingest` again.

- Phase 5, matcher: rule-based duplicate matcher in `src/backend/dedupe/`
  (decision 0018). Measure it with `python -m backend.dedupe.measure --seed 42`.
- Phase 5, proposals table: `dedupe_proposals`, migration 0006, module
  `backend/dedupe/proposals.py` (decision 0019). After upgrading, run
  `alembic -c src/backend/db/alembic.ini upgrade head`.
- Phase 5, review API: `/dedupe/proposals` list, detail, propose, decide
  (decision 0020). Walkthrough in [manual-testing.md](manual-testing.md).

## Waiting for review

Two stacked pull requests, opened as drafts:

1. **#24, proposals table** (decision 0019). Base `main`. Merge this first.
2. **#25, review API** (decision 0020). Its base is #24's branch. After #24
   merges, GitHub moves it to `main` if #24's branch is deleted; otherwise
   click Edit next to #25's title and set the base to `main`. Merge it second.

After merging, Fetch and Pull, then run
`alembic -c src/backend/db/alembic.ini upgrade head` to add the proposals
table. Try it with "Reviewing duplicates over HTTP" in
[manual-testing.md](manual-testing.md).

## Front end (draft PRs, stacked)

Plain HTML/JS in `src/backend/web/static/`, served at `/app` (decision 0021).
Review in this order, each PR branches from the one before:

1. PR 26, sign-in: pick a test person (local environment only).
2. PR 27, Ask page: answer, status, source chips, records looked up.
3. PR 28, alumni and gifts: masked fields tagged, gifts only where permitted.
4. PR 29, duplicates: queue, side-by-side records, approve/reject,
   `records_unchanged`.
5. This PR, audit log page, plus these notes.

Try it: set `TRUSTDESK_ENVIRONMENT=local` and a signing secret, run `uvicorn`
on port 8001, open http://localhost:8001/app/. The Ask page needs a real model
provider. Checked by hand in a headless browser against a local database;
there are no automated browser tests.

Deployment files and runbook: `docker/compose.prod.yml`, `docker/Caddyfile`, [deploy-aws.md](deploy-aws.md) (untested on AWS).

Demo access code (decision 0028, branch claude/project-thread-ap45ba): outside
`local`, visitors type `TRUSTDESK_DEMO_ACCESS_CODE` before picking a person.
Sign-in tries 10 per 15 min per address, Ask 6 a minute per address, 200 model
requests a day for the server. No migration.

Left to do: AWS deployment run-through, sending the write-up and email, check the
Yale colors against yaleidentity.yale.edu (the site was unreachable when this
was built).

## Next

**Phase 5, duplicate cleanup with human approval**, remaining PR:
close out. Agreed:

- Approval only records the decision; nothing writes alumni data.
- A steward cannot approve their own proposal.
- The Ask agent stays read-only.
- Frontend and LLM judging are out of scope.

## Open issues

- One tool call per question, so a lookup by name followed by that donor's
  gifts is not possible yet (decision 0015).
- Real-model routing and tool picking are unmeasured; so is answer wording.
- Prompt injection has one layer of defence and no adversarial tests.
- Abstain thresholds were tuned on the golden set; no held-out set yet. The
  similarity floor has a thin margin (decision 0017).
- Gateway model prices are estimates.
- `/dedupe` has no rate limit. Rate limits and the daily cap are in memory, so a
  restart resets them (decision 0028).
- A proposal whose record changed must be rejected, and the one-per-pair rule
  then blocks proposing it again (decision 0019). A "superseded" status would
  fix this if it matters.
- xAI marks its chat-completions endpoint as deprecated; the Grok provider
  uses it today and should move to the Responses API later (decision 0023).
- The director cannot see the duplicate queue: there is no read-only
  permission for proposals yet (decision 0022).

The evaluation items are planned for Phase 6.

## Commands

PowerShell, from the repo root, virtual environment active.

```powershell
pip install -e ".[dev]"
docker compose --env-file .env -f docker/compose.yml up --build
alembic -c src/backend/db/alembic.ini upgrade head
python -m data.generators --load
python scripts\ask_agent.py --role gift_officer --staff-id 4 "Find alumni with last name Smith"
ruff check .
ruff format --check .
pytest
```

The agent needs a real model provider; the default fake model declines every
question. Database tests run only when `TRUSTDESK_TEST_DATABASE_URL` is set.
More in [README.md](../README.md) and [manual-testing.md](manual-testing.md).

## Front end redesign (branch claude/project-thread-49pxpb, no PR yet)

Step A done: left sidebar (pages a role cannot open are greyed with a reason),
home page with a "Get started" box and four sign-in cards (Can / Can't / Try),
one test person per role (staff 9, 4, 2, 1). Next: B, an Office policies page;
C, Ask examples and an honest "no language model connected" message.

## UI redesign, backend half (branch claude/ui-redesign, no PR yet)

- Director role: Elena Brooks, staff 13, reads everything, writes nothing.
  Migration 0007, decision 0022. Replaces the administrator in the picker.
  After pulling: `alembic -c src/backend/db/alembic.ini upgrade head`; reload
  the synthetic data to add her staff row (optional, sign-in works without it).
- xAI Grok provider: `TRUSTDESK_LLM_PROVIDER=xai`, key in `XAI_API_KEY` (or
  `GROK_API_KEY`), decision 0023. Compose now passes model settings and keys.
- Groq (the demo key): `TRUSTDESK_LLM_PROVIDER=groq`,
  `TRUSTDESK_LLM_MODEL=openai/gpt-oss-20b`, `GROQ_API_KEY` (Llama models are
  Enterprise-only on Groq now and answer 404). A rate limit ends in "busy, try
  again in a moment"; a wrong model or key in "check the model settings"
  (decision 0024).
- Front end rebuilt (decision 0026): one-screen landing page, sidebar shell,
  dashboard with "Not permitted" tiles and a "Try these 4 things" list, alumni
  list and profile tabs, Ask side panel with green/red examples and "Show me",
  duplicate work queue, audit log. After loading data, run
  `python scripts/seed_demo_duplicates.py` so the queue has work in it.
  Not built: a Documents page (no endpoint yet). One PR at the end.
- Donor details (migration 0008, decision 0025): pledges, giving level (derived),
  do-not-call / do-not-email (honoured by Ask and the profile), career, record
  source. Read-only `/office/*` endpoints for the new pages, shapes in
  [office-api.md](office-api.md). After pulling: `alembic ... upgrade head`, then
  `python -m data.generators --load --replace` to fill the new fields.

## Ask on Groq's free plan (branch claude/groq-ask-fix)

The assistant panel now shows the server's own error reply. A spent daily
allowance has its own reply; per-minute limits are waited out (up to 30 s).
Requests are about a third smaller (decision 0024, "Update"). Merged as PR 39.

## Ask examples checked (branch claude/ask-examples, draft PR)

Counting tools, reply kinds (red cross only for a real permission refusal),
examples in `web/static/examples.json`, and `scripts/check_examples.py`
(decision 0027). With the app running: `python scripts/check_examples.py --quick`
(one green and one red per person) or without `--quick` for all of them.
`--offline` uses a stand-in model; `tests/integration/test_examples.py` runs
that in CI. No migration.
