# 0002: Python project setup

- **Status:** Accepted
- **Date:** 2026-12-20
- **Phase:** 0

## The problem

Before any real feature, the backend needs a skeleton that installs the same way on every machine, starts, and has one passing test. Later phases build on it, so the choices here are cheap now and costly to change later.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Project file | `pyproject.toml` (PEP 621) with setuptools | One standard file for metadata, dependencies, and tool config. `pip install -e ".[dev]"` just works on Windows. | Poetry or uv: good tools, but one more thing to install and learn. Can switch later because the file is standard. |
| Code location | `src/backend/` ("src layout") | Tests import the installed package, not whatever is in the current folder, which catches packaging mistakes early. Matches the approved folder structure. | Flat `app/` folder: simpler, but hides import problems. |
| App creation | `create_app()` factory, plus a module-level `app` for uvicorn | Each test builds its own app with its own settings, so no hidden global state. | A single global `app`: shorter, but harder to test. |
| Settings | `pydantic-settings`, env vars with a `TRUSTDESK_` prefix, `.env` for local use | Typed and validated at startup. Secrets stay out of code and out of git. Every setting has a safe default. | `os.environ` calls scattered through the code: no validation, easy to typo. |
| Lint and format | ruff (rules E, F, I, B, UP), line length 100 | One fast tool for linting, import order, and formatting. | flake8 + black + isort: three tools doing one job. |
| Tests | pytest with FastAPI's TestClient (needs httpx); `pythonpath = ["src"]` | Standard, readable, and tests run even before the package is installed. | unittest: more boilerplate. |
| Python version | 3.12 or newer | Modern typing syntax (`X | None`), supported by every library we plan to use. | 3.11: works, but no reason to go older. |

## What this costs

- Some extra files up front (`__init__.py` files and a config module) for a service that only has one endpoint.
- Settings use one environment-variable prefix, so every future setting needs it too.

## Risks

- **Dependency versions drift.** Dependencies use minimum versions only. A lockfile or pinned CI install can be added in the CI step if builds become unreliable.
- **Windows execution policy** can block the venv activate script. The README gives the one-line fix.
