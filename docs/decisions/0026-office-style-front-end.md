# 0026: An office-style front end in one page, with no build step

- **Status:** Accepted
- **Date:** 2026-12-21
- **Phase:** 7 (front end and demo)

## The problem

The first pages proved the rules worked but felt like a test harness: staff
numbers, permission codes, record ids, and a blank Ask box with nothing to look
at. Someone trying it for five minutes should feel they are using an
advancement office's own tool, and see at a glance what each role may and may
not see.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Stack | Plain JavaScript modules and one stylesheet, served by the backend at `/app/` | Nothing to build, so the Docker image stays one Python stage. The screens are tables, tabs and forms; a framework would add a toolchain for little gain. | React or Svelte with a Node build stage in the Dockerfile. |
| Shape | One HTML page with `#/` addresses (dashboard, alumni, a profile, duplicates, audit log) | The sidebar, top bar and Ask panel stay put while pages change, so a conversation with the assistant survives moving around. | One HTML file per page, which reloaded the panel each time. |
| Closed data | A red cross with "Not permitted" and the reason the API gives, wherever a field, tile, tab or page is closed | The visitor sees the rule at work instead of a gap. The reason comes from the server, so the page cannot invent access. | Hiding closed parts. |
| Words on screen | Names, never ids; no permission codes or technical terms. A test scans each script's visible sentences for them | A hiring manager or office user should never have to decode the screen. | Relying on review alone. |
| Ask examples | Per role, one green "works" and one red "refused" question taken from the 100-question test set, plus "Show me" which runs both | A visitor never faces a blank box, and sees a refusal on purpose. | Free typing only. |
| Duplicate demo data | `scripts/seed_demo_duplicates.py` moves five known duplicates into Daniel's portfolio and has him suggest three | Generated duplicates are unassigned, so a gift officer could see none and the queue started empty. Only the assignment changes, never a name, gift or contact. | Changing the generator, which would shift the golden set. |

## What this costs

- No component library: consistency depends on the shared helpers in
  `core.js` and the one stylesheet.
- No automated browser tests; pages were checked by hand in a headless browser
  against a local database for each of the four people.
- The green Ask examples answer only with a real model configured; the fake
  model refuses everything.
