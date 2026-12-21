# src/backend/dedupe/

Finds alumni records that may be the same person, and keeps the queue of proposed pairs for a data steward to decide. It never changes alumni data.

- `matcher.py`: `find_duplicates(rows)` returns pairs with a score and readable reasons. `score_pair(a, b)` scores any one pair.
- `nicknames.py`: the nickname table.
- `proposals.py`: `propose`, `decide`, `list_proposals`, `get_proposal`. Rules are checked here and again by the database (migration 0006).
- `measure.py`: scores the matcher against the generator's answer key (`python -m backend.dedupe.measure --seed 42`).

Decisions: `docs/decisions/0018-rule-based-duplicate-matcher.md`, `docs/decisions/0019-duplicate-proposals-table.md`.
