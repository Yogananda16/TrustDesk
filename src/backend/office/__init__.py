"""Read-only views for the office pages: dashboard, alumni list, profile, my view.

Every query runs through `as_principal`, so Postgres row-level security decides
which rows come back, and the permission table decides which sections are
shown at all. A section a role may not read is returned as
`{"restricted": true, "reason": ...}` and never holds the value. Decision 0025.
"""
