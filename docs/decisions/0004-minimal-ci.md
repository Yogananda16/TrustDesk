# 0004: Minimal CI with GitHub Actions

- **Status:** Accepted
- **Date:** 2026-12-20
- **Phase:** 0

## The problem

Every pull request should be checked automatically before merge, so a broken lint rule, failing test, or broken Docker build is caught by a machine and not by me noticing later. The checks must stay fast, or they get skipped and ignored.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Checks | Two jobs in one workflow: lint + format + tests, and a Docker build check | These are the three things that can break the project today. Both jobs run in parallel. | A bigger pipeline (matrix of Python versions, deploy steps): slower, and nothing to deploy yet. |
| When it runs | Pull requests, and pushes to `main` | PRs are checked before merge; `main` is checked after merge too. | PRs only: misses a bad merge result on `main`. |
| Skip rule | `paths-ignore` for `**.md` and `docs/**` | A README or decision-note change cannot break code, so it should not spend CI minutes. | Always run: simple, but wasteful for docs-only PRs. |
| Stale runs | `concurrency` group per branch with `cancel-in-progress` | A new push cancels the older run, so only the latest commit is checked. | No cancel: queued old runs waste time. |
| Speed | pip cache (keyed on `pyproject.toml`) and Docker layer cache (GitHub Actions cache) | Reinstalling the same dependencies every run is the slowest part. | No cache: first-run speed on every run. |
| Format check | `ruff format --check` in CI, not auto-fix | CI should report, not change code. Fix locally with `ruff format .`. | Auto-commit fixes: surprising and noisy history. |
| Safety | Read-only token (`contents: read`), no secrets, no LLM calls, `timeout-minutes: 10` | A CI run can never leak a key or spend money, and a stuck job stops by itself. | Default token permissions: broader than needed. |
| Docker | Build only, `push: false` | Proves the image builds. Publishing images is a deploy concern (Phase 7). | Pushing images now: needs a registry and secrets. |

## What this costs

- A few minutes of free GitHub Actions time per code PR.
- Action versions (`@v4`, `@v5`) are tags that can change underneath us. Pinning to exact commits is safer and can wait until before the AWS deploy.

## Risks

- **A docs-only PR does not run CI.** If I later make these checks required in branch protection, a skipped workflow can leave a PR waiting forever. Decide that when turning protection on (running a small always-on job is the usual fix).
- **Cache can go stale.** If a build behaves strangely, clear the cache in the repo's Actions settings.
- **Heavy checks are not here on purpose.** Evals that call a model, and chaos tests, are added in Phase 6 and run only on AI-related changes, so everyday PRs stay fast.
