# Roles, permissions, and signed tokens

**What it is:** a permission table says what each role may do. A signed token (a JWT) is a small string the server hands a user after sign-in, which proves who they are on every later request.

**Why here:** TrustDesk's promise is that each role sees only what it should. That needs an answer to "who is asking?" that cannot be faked, and one clear place that says what each role may do.

**How it works**
- The token holds the staff id, the role, and an expiry, all signed with a secret. Change one character and the signature no longer matches.
- The server checks the signature, the expiry, and who issued it, then builds a `Principal` with that role's permissions.
- Deny by default: a role has only what is written down for it, so forgetting to grant something fails closed, not open.
- Not signed in is `401`; signed in but not allowed is `403`.

**A surprise:** the obvious shortcuts are the dangerous ones. A default signing secret in the example file would eventually be used in production, so there is no default. PyJWT also warns when an HMAC key is under 32 bytes, which is why short secrets are refused outside local development. And an attacker can edit a token to say `alg: none`, so the allowed algorithms are a fixed list, never read from the token.
