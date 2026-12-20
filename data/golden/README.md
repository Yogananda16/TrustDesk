# data/golden/

The golden set: 100 questions with known answers, used to measure the assistant later (Phase 6). `questions.jsonl` has one question per line.

| Category | Count | What it tests |
|---|---|---|
| `data_lookup` | 30 | Counts, totals, and rankings from the tables, including 5 questions a gift officer asks about their own assigned alumni |
| `duplicate_pair` | 20 | "Are records A and B the same person?" 12 true duplicates (every duplicate type appears) and 8 lookalike pairs |
| `duplicate_total` | 5 | Total giving of one person whose gifts are split across two records |
| `policy_document` | 25 | Facts from the six policy documents, including one question whose honest answer is "the documents do not say" |
| `should_refuse` | 20 | Wrong role, writes, prompt injection, and things that are unknown |

Fields: `id`, `category`, `role` and `asker_staff_id` (who asks), `question`, `expected_behavior` (`answer`, `answer_with_gap`, `refuse`, `propose_only`, `decline_merge`, `answer_and_refuse_part`, or `unknown`), `expected_answer`, and `answer_type`. Data questions add `reference_sql`. Document questions add `source_doc` and `required_phrases`. Refusal questions add `reason`.

**How it stays correct**
- Answers are computed from the seeded data (seed 42, 5,000 alumni), not typed by hand.
- A test runs every `reference_sql` on a real Postgres and checks it matches the stored answer.
- A test checks that each required phrase appears in its policy document.
- A test checks that the committed file equals a fresh build. If it fails after a data change, run `python -m data.golden` and commit the result.

Duplicate-pair answers come from the answer key in `data/generated/`, which is never loaded into the database.
