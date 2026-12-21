# Human approval: a second person and a stale check

**What it is.** A change is proposed by one person and decided by another, and the decision is kept as a record that cannot be edited later. Sometimes called the four-eyes rule.

**Why it is here.** Duplicate proposals in Phase 5. A steward approves or rejects a pair; nobody decides on their own proposal, and a decided proposal never changes.

**How it works.** The `dedupe_proposals` table holds the pair, the score and reasons, who proposed it, and, once decided, who decided and when. Row-level security decides who may insert and update, a trigger stops any change after the decision, and another trigger writes the audit entry in the same transaction.

**One surprise.** The hard part is not who may click approve, it is what they approved. If a record changes between the proposal and the decision, the steward approves something they never saw. So the database keeps a fingerprint (an md5 of the whole row) from proposal time and refuses approval when it no longer matches.
