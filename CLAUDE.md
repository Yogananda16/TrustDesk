# Working in this repo

TrustDesk: a secure internal AI assistant for a synthetic alumni/advancement
office, built one small PR at a time. Start with [README.md](README.md) for
what this is and how to run it. This file is for an AI session picking the
work back up; it points at files instead of repeating them.

## Where to look before doing anything

- **Start here:** `docs/STATUS.md` (done, next, open issues, commands).
- **Phase overview:** README.md, "Build Phases and Status".
- **Why something is built the way it is:** `docs/decisions/`, one numbered
  note per decision (problem, choice, cost, risk). Read the latest few before
  touching that area.
- **What a concept means here, with a surprise worth knowing:**
  `docs/learning/`.
- **Who may do what:** `docs/architecture/roles.md`.
- **Repo layout:** README.md, "Repository Structure".

## How to work here

- One step at a time. Finish one small, reviewable PR, explain the decisions
  made, and stop for review before starting the next.
- Small PRs over one large one, even if it means more of them.
- After a step, report only the decisions made, not a replay of the work.
- Add a decision note in `docs/decisions/` for anything with a real
  trade-off, and a short `docs/learning/` note for a concept worth
  explaining, in the same PR as the feature.
- This repo is read by hiring managers. Keep docs, comments, and commit
  messages to the project itself: what it is, why it's built this way, how
  it works. Nothing about job-application prep belongs in any repo file.
- Run `ruff check .`, `ruff format --check .`, and `pytest` before opening a
  PR. `pytest` skips tests that need a database unless
  `TRUSTDESK_TEST_DATABASE_URL` is set; CI always sets it and fails rather
  than skip if it's missing.
- All data is synthetic. Nothing in this project writes alumni data; reads
  go through row-level security (`docs/decisions/0010-...`), and the
  assistant only gets the fixed, read-only tools in
  `src/backend/tools_mcp/`.

## Token and model rules

- Before a task, say which model fits and when to run `/model`; never switch
  it yourself. Sonnet: normal code, docs, tests. Opus: only agent design,
  security, tricky debugging.
- Read only the files you need. Don't scan the whole repo; prefer grep and
  targeted reads over reading large files.
- Keep replies short. Plan first for anything over a small change.
- Remind the user to run `/clear` after each merged PR, and `/compact` if a
  session runs long.
- After each task, update `docs/STATUS.md` so a fresh session can start from it.
- Keep this file under about 60 lines.
