# 0021: Plain web pages served by the backend, with a local-only role picker

- **Status:** Accepted
- **Date:** 2026-12-21
- **Phase:** 7 (front end)

## The problem

Every phase so far is reachable only through scripts and HTTP calls. Someone using TrustDesk needs to sign in as a role, ask a question, look up an alumnus, review a duplicate and see the audit trail, without a toolchain in the way.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Framework | Plain HTML, CSS and JavaScript modules in `src/backend/web/static/`, mounted at `/app` | No build step, no node install, nothing to keep in step with the Python version. The pages are small. | A React or Vue app with its own server and build. |
| Hosting | The existing FastAPI app serves the files | One process, one origin, so no CORS settings to get wrong. | A separate static host. |
| Access rules | None in the pages | A page hides nothing the server would send. Every page calls the same endpoints as any other client, and the server and database decide. A bug in a page cannot leak data. | Hiding menu items by role as the only control. |
| Sign-in | `POST /auth/dev-login`: choose one of five fixed test people, get a token. Exists only when `TRUSTDESK_ENVIRONMENT=local`; elsewhere it answers 404 | There is no identity provider yet. The caller names a person, never a role, so a role cannot be invented. | Typing a role and staff id, or a shared password. |
| Token storage | `sessionStorage` | Cleared when the tab closes; not sent to other sites. | `localStorage`, which lasts for ever. |
| Output | Server text is set with `textContent` only | A name or note containing markup cannot run as script. | Building HTML strings. |
| Styling | Yale Blue (#00356b) with its supporting blues and grays; Baskerville/Georgia headings and Helvetica body | Matches the office the project imagines. The Yale typefaces are licensed, so fallbacks are used. | Bundling the licensed fonts. |

## What this costs

- **No real sign-in.** Anyone who can reach a local server can pick any test person. That is why the picker is switched off outside `local`.
- **No automated browser tests.** Tests cover the endpoints and that pages are served; what a page looks like is checked by hand.
- **Colors from memory.** The Yale identity site was not reachable while this was built, so the palette should be checked against it.

## Risks

- A deployment that sets `TRUSTDESK_ENVIRONMENT=local` by mistake would expose the picker. Deployment work must set the environment and a real signing secret (`check_secret` already refuses placeholders outside `local`).
