# Office API (`/office/*`)

Read-only endpoints behind the office pages. All need `Authorization: Bearer
<token>` (from `POST /auth/dev-login` locally). Every data call is written to
the audit log. Decision: [0025](decisions/0025-donor-details-and-office-api.md).

**The one rule for the front end:** any field or section the signed-in role may
not read comes back as

```json
{"restricted": true, "reason": "Giving is limited to gift officers (their own donors), data stewards and the director."}
```

and never contains the value. Show it as a "Not permitted" badge with the reason
on hover. A section is never just left out.

Money is in cents (`*_cents`). Dates are `YYYY-MM-DD`. The synthetic data ends
on 2025-12-31, so "this year" is 2025 (`giving.year`, `as_of`).

## `GET /office/my-view`

For the "My view" banner. Needs no database.

```json
{
  "staff_id": 9, "role": "student_caller", "role_title": "Student Caller",
  "row_scope": "all", "rows": "All alumni records.",
  "can_see": ["Names, class years, schools and degrees", "..."],
  "cannot_see": [{"label": "Gifts, lifetime giving and giving level", "reason": "..."}],
  "can_do": [],
  "cannot_do": [{"label": "Suggest a duplicate merge", "reason": "..."}],
  "never": "Nobody can change alumni or gift records from TrustDesk."
}
```

## `GET /office/dashboard`

| Key | Shape | Restricted unless |
|---|---|---|
| `scope` | `all` or `assigned_only` (gift officers: only their portfolio is counted) | |
| `alumni` | `{total, active, deceased, do_not_contact}` | alumni.read_basic |
| `giving` | `{year, this_year_cents, this_year_gifts, this_year_donors, donors, prospects, by_level: {prospect, annual, leadership, major: {count, lifetime_cents}}}` | gift.read |
| `pledges` | `{open_count, open_outstanding_cents, due_within_180_days}` | gift.read |
| `recent_gifts` | list of 5 `{alumni_id, name, amount_cents, gift_date, fund}` | gift.read |
| `duplicates` | `{pending}` | dedupe.propose |
| `data_health` | `{missing_email, missing_phone, missing_address, do_not_call, do_not_email, not_updated_in_3_years}` (living alumni) | alumni.read_contact |
| `recent_events` | list of 5 `{id, name, event_type, event_date, location, attendees}` | event.read |
| `as_of` | date of the newest data this role can see | |

## `GET /office/alumni`

Query: `q` (name, partial), `class_year`, `giving_level`
(`prospect|annual|leadership|major`), `donor_status` (`donor|prospect`), `sort`
(`name|class_year|lifetime_giving|last_gift`), `order` (`asc|desc`), `page`
(from 1), `page_size` (1-100, default 25).

Filtering or sorting by giving without gift access is **403** (it would reveal
giving one yes/no at a time). A bad value is 422.

```json
{
  "scope": "all", "page": 1, "page_size": 25, "total": 5000,
  "items": [{
    "id": 226, "name": "Heather Abbott", "first_name": "Heather", "last_name": "Abbott",
    "class_year": 1990, "school": "College of Arts and Sciences", "degree": "BA",
    "status": "active", "employer": "Sound View Biotech", "job_title": "Chief Scientific Officer",
    "assigned_officer_id": null,
    "location": "New Haven, CT",           "do_not_call": false, "do_not_email": false,
    "giving_level": "leadership",          "lifetime_cents": 250000, "last_gift_date": "2024-05-01"
  }]
}
```

`location`, `do_not_call`, `do_not_email` need contact access; `giving_level`,
`lifetime_cents`, `last_gift_date` need gift access. Otherwise each is a
restricted marker.

## `GET /office/alumni/{id}`

404 if the record does not exist or the role may not see it (a gift officer
asking for someone else's alumnus); the two are not told apart.

| Section | Shape | Restricted unless |
|---|---|---|
| `overview` | `{name, first_name, last_name, preferred_name, former_last_name, class_year, school, degree, status, assigned_officer_id}` | |
| `career` | `{employer, job_title}` | |
| `record` | `{source, updated_on}`: where the last update came from | |
| `contact` | `{email, phone, email_withheld, phone_withheld, do_not_call, do_not_email, address: {address_line1, city, state, postal_code, country}}` | alumni.read_contact |
| `giving` | `{summary: {gift_count, lifetime_cents, first_gift_date, last_gift_date, giving_level, donor_status}, gifts: [...25 newest], pledges: [{id, amount_cents, paid_cents, balance_cents, fund, pledged_on, due_by, status}]}` | gift.read |
| `engagement` | `{events: [{id, name, event_type, event_date, location}]}` | event.read |
| `activity.timeline` | up to 15 `{kind: gift|event|record_update, date, detail}`, newest first; gifts only with gift.read | |
| `activity.audit` | up to 10 `{id, at, staff_id, role, tool, outcome}` that touched this record | audit.read |

A phone or email whose person asked not to be called or emailed is `null`, with
`phone_withheld` / `email_withheld` true. Show "Withheld: do not call". The Ask
assistant gets the same rule.

## Who gets what (test people)

| Person | Rows | Giving and pledges | Contact | Events | Duplicates | Audit |
|---|---|---|---|---|---|---|
| Maya, student caller (9) | all | restricted | restricted | yes | restricted | restricted |
| Daniel, gift officer (4) | his portfolio | his donors | his alumni | yes | his pairs | restricted |
| Priya, data steward (2) | all | yes | yes | yes | yes | restricted |
| Elena, director (13) | all | yes | yes | yes | restricted | yes |
