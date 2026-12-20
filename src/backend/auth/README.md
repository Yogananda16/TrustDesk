# src/backend/auth/

Who the caller is, and what their role may do. **Deny by default:** a role has only the permissions written down for it.

- `permissions.py` is the one place that answers "may this role do this?". It holds the roles, the permission list, the role-to-permission table, the row scope (all alumni, or only assigned ones), and which permission each document tier needs.
- `tokens.py` issues and verifies signed tokens (JWT, HS256), and refuses a placeholder or too-short signing secret outside local development.
- `dependencies.py` turns the `Authorization: Bearer ...` header into a `Principal`, and gives `require(permission)` for endpoints. Not signed in is 401; signed in but not allowed is 403.
- `issue_token.py` mints a token for local development: `python -m backend.auth.issue_token --staff-id 2 --role data_steward`.

| Role | Rows | May read |
|---|---|---|
| `student_caller` | all alumni | names and class years, events, public documents. No gifts, no contact details. |
| `gift_officer` | assigned alumni only | contact details, gifts, staff documents. May propose a merge. |
| `data_steward` | all alumni | contact details, gifts, staff documents. May propose and approve merges. |
| `admin` | all alumni | all document tiers (HR included), staff management, audit log. **No gift data.** |

Nothing here can write alumni data. A merge can only be proposed, and a person approves it.

The same decisions are enforced again in the database with row-level security, so a mistake in this code is not enough to leak data.
