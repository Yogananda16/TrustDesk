# 0009: Roles and signed tokens

- **Status:** Accepted
- **Date:** 2026-12-20
- **Phase:** 2

## The problem

Every later part of TrustDesk (retrieval, the agent, the dedupe workflow) has to know who is asking and what they may see. That answer needs one home, and it needs to be hard to get wrong by accident.

## Decisions

| Decision | Choice | Why | Alternative not chosen |
|---|---|---|---|
| Permission model | One table in `permissions.py` listing every permission each role has, written out in full | Deny by default: a new role gets nothing until someone adds a line. The whole policy fits on one screen and can be read by a non-programmer. | Checks scattered through endpoints: impossible to review as a whole. |
| Roles | The four that already exist in the data: `student_caller`, `gift_officer`, `data_steward`, `admin` | They match the `staff_users` table, the generated data, and the golden set. Adding roles now would mean a migration and rebuilding the golden answers for no new insight. | Six finer-grained roles: more realistic for a large office, but it would invalidate Phase 1's data and answers. |
| Admin access to gifts | Admins may **not** read gift data | Least privilege: running accounts does not require donor finances. It also gives the evals a realistic case where a powerful role is still refused. | Admin as a super-user: the usual shortcut, and the usual way data leaks. |
| Writes | There is no write permission at all | The promise of the project is that AI never changes data on its own. If the permission does not exist, no code path can grant it. A test asserts this. | A write permission "for later": it would quietly become usable. |
| Row scope | A separate `RowScope` (`all` or `assigned_only`) alongside permissions | "Which rows" and "which fields" are different questions. Gift officers see every column, but only for their own alumni. | Folding scope into permissions: would need a permission per role. |
| Sign-in | Signed tokens (JWT, HS256) carrying staff id and role, valid 8 hours, minted by a local-only CLI | Stateless and standard, with no database lookup per request. No fake password endpoint is shipped, which would be a real hole in a public repository. | A login endpoint with passwords now: the synthetic data has no passwords, and a stub login is worse than none. |
| Token checks | A fixed algorithm list, a required issuer, required claims, and a rejected unknown role | Blocks the well-known attacks: swapping the algorithm to `none`, editing the role, replaying a token from another system. Each has a test. | Default decoding: accepts more than it should. |
| Secret handling | No default secret. Outside local development, placeholder values and anything under 32 bytes are refused at use. | A signing key must never come from a file in this repository, and a short HMAC key weakens the signature (RFC 7518). | A default secret for convenience: convenience is how it reaches production. |
| Error codes | 401 when not signed in (with a `WWW-Authenticate` header), 403 when signed in but not allowed, 500 if the server has no secret | A caller can tell the difference between "log in" and "not for you". A misconfigured server fails loudly instead of letting people through. | Returning 404 to hide endpoints: hides our own bugs too. |

## What I checked

72 unit tests pass, including tokens signed with the wrong secret, edited payloads, an `alg: none` token, an expired token, a token from another issuer, an unknown role, and a bad staff id. I also ran it end to end: minted a token with the CLI, called `/auth/whoami`, and confirmed 401 for a missing and a tampered token, and that `production` refuses the example secret.

## What this costs

- A role change does not take effect until the person's token expires (up to 8 hours).
- `pyjwt` is a new dependency.
- Tokens are minted by hand in development. Real sign-in is deployment work (Phase 7).

## Risks

- **Anyone with the signing secret can mint any role.** That is how shared-secret tokens work. The secret stays out of git, and the rules above stop a weak one being used outside local development.
- **This layer alone is not enough.** A bug here would leak data. That is why the next PR puts the same rules into Postgres as row-level security, so two independent layers have to fail together.
- **The permission table and the document tiers are two lists.** A test checks they agree, so they cannot drift apart silently.
