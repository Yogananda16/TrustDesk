# Duplicate matching

**What it is.** Deciding whether two records describe the same person, when no shared ID exists.

**Why it is here.** Phase 5 lets a data steward approve or reject proposed duplicates. The proposals need a score and reasons a person can check.

**How it works.** Compare a pair field by field. Evidence for (same email, a nickname, a former surname) adds points, evidence against (a different first name) subtracts, and a blank does nothing. Pairs scoring 7.0 or more are proposed. To avoid comparing every pair, only records in the same class year are compared.

**One surprise.** The first version proposed over a thousand wrong pairs. Two causes: strangers share a phone number in synthetic data, and a shared surname plus the same school and degree was enough on its own. Subtracting points for a different first name fixed most of it. A rule that only adds evidence cannot say "these are different people".
