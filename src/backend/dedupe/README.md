# src/backend/dedupe/

Finds alumni records that may be the same person. Plain rules, no model, no database, and it never changes data.

- `matcher.py`: `find_duplicates(rows)` returns pairs with a score and readable reasons. `score_pair(a, b)` scores any one pair.
- `nicknames.py`: the nickname table.
- `measure.py`: scores the matcher against the generator's answer key (`python -m backend.dedupe.measure --seed 42`).

Decision: `docs/decisions/0018-rule-based-duplicate-matcher.md`.
