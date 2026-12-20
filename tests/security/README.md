# tests/security/

Tests that try to break the access rules on purpose.

They talk to Postgres directly, not through the API, because that is what a bug, an attacker, or an AI writing its own query would do. If these pass, the rules hold even when the application layer is wrong.

What they cover: a student caller reaching gifts (directly and through a join), a gift officer reaching another officer's portfolio, contact details surviving masking, staff listings, writes of every kind, a role trying to turn off row-level security, an unknown or missing role, and settings leaking between requests. Two tests compare the database's behavior against the permission table in Python, so the two cannot drift apart.

They need `TRUSTDESK_TEST_DATABASE_URL` and are skipped without it. CI sets it.
