# Security and privacy

The short list of what protects the data. Each point links to where it is explained or tested.

- **Synthetic data only.** Nothing here comes from a real person or office.
- **Deny by default.** A role has only the permissions written for it. Not signed in is `401`, not allowed is `403`. See [roles and access](architecture/roles.md).
- **Two layers of enforcement.** The API checks the permission, and Postgres row-level security checks it again ([decision 0010](decisions/0010-row-level-security-and-masking.md), [learning note](learning/row-level-security.md)).
- **No write permission exists.** Approving a duplicate records a decision and changes no alumni row. A record that changed after it was suggested cannot be approved ([decision 0019](decisions/0019-duplicate-proposals-table.md)).
- **Separation of duties.** Nobody decides on their own suggestion, and the director reads everything but decides nothing ([note](learning/separation-of-duties.md)).
- **Everything is logged.** Each tool call, allowed or refused, lands in an audit log ([decision 0011](decisions/0011-read-only-tools-and-audit-log.md)).
- **Documents are filtered before the model sees them.** Retrieval runs inside the database, so restricted text never reaches a prompt ([rag.md](rag.md)).
- **Secrets stay in `.env`.** Nothing sensitive is committed. The public demo needs a shared access code and rate-limits sign-in and Ask ([decision 0028](decisions/0028-demo-access-code-and-limits.md)).
- **Tests try to break it.** `tests/security/` covers wrong roles, wrong rows and tools a role should not have.
