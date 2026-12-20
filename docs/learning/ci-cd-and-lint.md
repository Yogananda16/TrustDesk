# CI/CD and Linting

**What it is:** CI (continuous integration) runs automatic checks on every pull request. A linter (ruff) checks code style and common mistakes without running the code.

**Why here:** a machine catches a broken test, a style problem, or a broken Docker build before anything is merged.

**How it works**
- GitHub Actions runs `.github/workflows/ci.yml` on pull requests and on pushes to `main`.
- One job runs ruff (lint and format check) and pytest, with a throwaway Postgres for the migration test. A second job builds the Docker image without pushing it.
- Docs-only changes skip CI, and a new push cancels the older run.
- Caches for pip and Docker layers keep runs short.

**A surprise:** CI did not start at first. No run showed on the PR, and GitHub's merge status stayed on "checking". It only ran after Actions settings were saved and a new pull request changed the workflow file. We never pinned down the exact cause.

**Interview question:** *What is the difference between CI and CD?*
CI automatically checks every change (lint, tests, build). CD automatically delivers or deploys a change that passed. TrustDesk has CI now; deployment comes in Phase 7.
