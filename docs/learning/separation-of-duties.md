# Separation of duties

**What it is.** Splitting a sensitive job so that no single person can do all of
it. In TrustDesk: a gift officer or steward *proposes* a duplicate merge, a
different steward *approves* it, and the director, who can *see* everything,
can do neither.

**Why it helps.** Mistakes and misuse both need one person to have the whole
chain. A director who could read every record and also approve changes could
make a bad change look fine. Seeing is not deciding.

**How it is enforced here.** Twice. The permission table in
`src/backend/auth/permissions.py` gives the director no `dedupe.*` permission,
so the API answers 403. The database's row policies on `dedupe_proposals` name
only gift officers and stewards, so even a query that skips the API is refused.
`tests/security/test_director_access.py` tries both paths.

**The surprise.** The widest reader is often the safest person to keep away
from writes, not the most trusted one to give them to. Broad reading access is
already the most attractive account to steal; adding write access to it would
make one stolen login enough.

See [decision 0022](../decisions/0022-director-role.md).
