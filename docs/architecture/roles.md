# Roles and Access

Access is **deny by default**: a role has only the permissions written down for it. The permission table lives in [`src/backend/auth/permissions.py`](../../src/backend/auth/permissions.py).

| Role | Alumni rows | May read | May not read | May change data? |
|---|---|---|---|---|
| `student_caller` | all | names, class years, school, contact status; events; public documents | gift amounts, contact details, staff and HR documents | No |
| `gift_officer` | assigned to them only | contact details, gifts, events, public and staff documents | other officers' alumni, HR documents | No. May propose a merge when both records are theirs. |
| `data_steward` | all | contact details, gifts, events, public and staff documents | HR documents | No. May propose merges, and approve or reject them, never their own. |
| `admin` | all | all document tiers including HR, staff management, the audit log | **gift amounts** | No. Manages accounts only. |
| `director` | all | everything: contact details, gifts, events, all document tiers including HR, the audit log | the staff account list | No. May not propose or decide merges. |

Three choices worth noting:

- **Admins cannot see giving.** Running the system does not require knowing how much people gave. The admin role stands in for HR in this fictional office.
- **The director sees everything and decides nothing.** She oversees the office, so she reads what every team reads, but she cannot propose or approve a merge ([decision 0022](../decisions/0022-director-role.md), [separation of duties](../learning/separation-of-duties.md)). She is the test person shown in the sign-in picker instead of the administrator.
- **Nobody writes alumni data.** There is no write permission at all. A duplicate can only be *proposed* for merging, and a person approves it (Phase 5).

## How it is enforced

1. **Signed tokens** say who the caller is and what role they hold. See [`src/backend/auth/`](../../src/backend/auth/README.md).
2. **The permission table** decides each request in the API. Not signed in is `401`; signed in but not allowed is `403`.
3. **Row-level security in Postgres** applies the same rules inside the database, so a bug in the API, or a query the AI writes itself, still cannot return rows a role may not see. Reads go through `as_principal()`, which drops to a read-only database role and names the caller for that transaction only. Contact details are blanked out by the `alumni_masked` view for roles that may not read them. See [decision 0010](../decisions/0010-row-level-security-and-masking.md).
4. **Retrieval filters by role** before any document text reaches the model (Phase 3).

Document tiers (`public`, `staff`, `hr_only`) live with the documents in [`data/policies/`](../../data/policies/README.md). A test checks that those tiers and this permission table agree.

Security tests in `tests/security/` try to break these rules on purpose.
