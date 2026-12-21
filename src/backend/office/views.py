"""The queries and shapes behind `/office/*`. See `docs/office-api.md`.

Rules that hold for every function here:

- SQL is fixed text with bound parameters. Sorting picks one of a few fixed
  ORDER BY clauses by name; caller text never becomes SQL.
- A section is computed only if the role holds its permission. Otherwise the
  query is not run and the section is a restricted marker. The database would
  return nothing anyway (row policies), but "nothing" would read as "zero",
  which is a wrong answer, not a safe one.
- Phone and email go through the same do-not-call / do-not-email rule as the
  Ask tools (`ALUMNI_COLUMNS` in `backend/tools_mcp/catalog.py`).
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

from backend.auth.permissions import Permission, RowScope, row_scope_for
from backend.auth.tokens import Principal

# Why a section is hidden, per permission. Shown to the person as is.
REASONS: dict[Permission, str] = {
    Permission.ALUMNI_READ_BASIC: "Your role cannot read alumni records.",
    Permission.ALUMNI_READ_CONTACT: (
        "Contact details are limited to gift officers (their own alumni), data stewards "
        "and the director."
    ),
    Permission.GIFT_READ: (
        "Giving is limited to gift officers (their own donors), data stewards and the director."
    ),
    Permission.EVENT_READ: "Event attendance is not part of your role.",
    Permission.DEDUPE_PROPOSE: "Only gift officers and data stewards work on duplicates.",
    Permission.AUDIT_READ: "Only the director and the administrator read the audit log.",
}

GIVING_LEVELS = ("prospect", "annual", "leadership", "major")
DONOR_STATUSES = ("donor", "prospect")
SORTS = {
    "name": "a.last_name {d}, a.first_name {d}, a.id",
    "class_year": "a.class_year {d} NULLS LAST, a.last_name, a.id",
    "lifetime_giving": "coalesce(g.lifetime_cents, 0) {d}, a.last_name, a.id",
    "last_gift": "g.last_gift_date {d} NULLS LAST, a.last_name, a.id",
}
GIFT_SORTS = {"lifetime_giving", "last_gift"}
MAX_PAGE_SIZE = 100


def restricted(permission: Permission) -> dict:
    return {"restricted": True, "reason": REASONS[permission]}


def _rows(conn: Connection, sql: str, **params: Any) -> list[dict]:
    return [dict(r) for r in conn.execute(text(sql), params).mappings()]


def _one(conn: Connection, sql: str, **params: Any) -> dict:
    return dict(conn.execute(text(sql), params).mappings().one())


def _name(row: dict) -> str:
    first = row.get("preferred_name") or row["first_name"]
    return f"{first} {row['last_name']}"


# ---------------------------------------------------------------- dashboard


def dashboard(conn: Connection, principal: Principal) -> dict:
    can = principal.can
    if not can(Permission.ALUMNI_READ_BASIC):
        return {"scope": "none", "alumni": restricted(Permission.ALUMNI_READ_BASIC)}

    alumni = _one(
        conn,
        """
        SELECT count(*) AS total,
               count(*) FILTER (WHERE status = 'active') AS active,
               count(*) FILTER (WHERE status = 'deceased') AS deceased,
               count(*) FILTER (WHERE status = 'do_not_contact') AS do_not_contact,
               max(source_updated_on) AS last_record_update
        FROM alumni_masked
        """,
    )
    as_of = alumni.pop("last_record_update")
    body: dict[str, Any] = {"scope": str(row_scope_for(principal.role)), "alumni": alumni}

    if can(Permission.GIFT_READ):
        latest = _one(conn, "SELECT max(gift_date) AS d FROM gifts")["d"]
        as_of = max(d for d in (as_of, latest) if d) if (as_of or latest) else None
        year = (latest or date.today()).year
        body["giving"] = _giving_overview(conn, year)
        body["pledges"] = _pledge_overview(conn, as_of or date.today())
        body["recent_gifts"] = _rows(
            conn,
            """
            SELECT g.alumni_id, a.first_name, a.last_name, a.preferred_name,
                   g.amount_cents, g.gift_date, g.fund
            FROM gifts g JOIN alumni_masked a ON a.id = g.alumni_id
            ORDER BY g.gift_date DESC, g.id DESC
            LIMIT 5
            """,
        )
        for gift in body["recent_gifts"]:
            gift["name"] = _name(gift)
    else:
        for key in ("giving", "pledges", "recent_gifts"):
            body[key] = restricted(Permission.GIFT_READ)

    if can(Permission.DEDUPE_PROPOSE):
        pending = _one(conn, "SELECT count(*) AS n FROM dedupe_proposals WHERE status = 'pending'")[
            "n"
        ]
        body["duplicates"] = {"pending": pending}
    else:
        body["duplicates"] = restricted(Permission.DEDUPE_PROPOSE)

    if can(Permission.ALUMNI_READ_CONTACT):
        stale = (as_of or date.today()) - timedelta(days=3 * 365)
        body["data_health"] = _one(
            conn,
            """
            SELECT count(*) FILTER (WHERE email IS NULL) AS missing_email,
                   count(*) FILTER (WHERE phone IS NULL) AS missing_phone,
                   count(*) FILTER (WHERE address_line1 IS NULL) AS missing_address,
                   count(*) FILTER (WHERE do_not_call) AS do_not_call,
                   count(*) FILTER (WHERE do_not_email) AS do_not_email,
                   count(*) FILTER (WHERE source_updated_on < :stale) AS not_updated_in_3_years
            FROM alumni_masked
            WHERE status <> 'deceased'
            """,
            stale=stale,
        )
    else:
        body["data_health"] = restricted(Permission.ALUMNI_READ_CONTACT)

    if can(Permission.EVENT_READ):
        body["recent_events"] = _rows(
            conn,
            """
            SELECT e.id, e.name, e.event_type, e.event_date, e.location,
                   count(ea.alumni_id) AS attendees
            FROM events e LEFT JOIN event_attendance ea ON ea.event_id = e.id
            GROUP BY e.id
            ORDER BY e.event_date DESC
            LIMIT 5
            """,
        )
    else:
        body["recent_events"] = restricted(Permission.EVENT_READ)

    body["as_of"] = as_of
    return body


def _giving_overview(conn: Connection, year: int) -> dict:
    overview = _one(
        conn,
        """
        SELECT CAST(coalesce(sum(amount_cents), 0) AS bigint) AS this_year_cents,
               count(*) AS this_year_gifts,
               count(DISTINCT alumni_id) AS this_year_donors
        FROM gifts
        WHERE gift_date >= make_date(:y, 1, 1) AND gift_date < make_date(:y + 1, 1, 1)
        """,
        y=year,
    )
    levels = _rows(
        conn,
        "SELECT giving_level, count(*) AS n, CAST(sum(lifetime_cents) AS bigint) AS cents "
        "FROM alumni_giving GROUP BY giving_level",
    )
    by_level = {level: {"count": 0, "lifetime_cents": 0} for level in GIVING_LEVELS}
    for row in levels:
        by_level[row["giving_level"]] = {"count": row["n"], "lifetime_cents": row["cents"]}
    donors = sum(v["count"] for k, v in by_level.items() if k != "prospect")
    return {
        "year": year,
        **overview,
        "donors": donors,
        "prospects": by_level["prospect"]["count"],
        "by_level": by_level,
    }


def _pledge_overview(conn: Connection, as_of: date) -> dict:
    return _one(
        conn,
        """
        SELECT count(*) AS open_count,
               CAST(coalesce(sum(amount_cents - paid_cents), 0) AS bigint)
                   AS open_outstanding_cents,
               count(*) FILTER (WHERE due_by <= CAST(:soon AS date)) AS due_within_180_days
        FROM pledges
        WHERE status = 'open'
        """,
        soon=as_of + timedelta(days=180),
    )


# ---------------------------------------------------------------- alumni list


class BadQuery(ValueError):
    """A filter or sort the caller may not use, or that does not exist."""


class Forbidden(PermissionError):
    pass


def alumni_list(
    conn: Connection,
    principal: Principal,
    *,
    q: str | None = None,
    class_year: int | None = None,
    giving_level: str | None = None,
    donor_status: str | None = None,
    sort: str = "name",
    order: str = "asc",
    page: int = 1,
    page_size: int = 25,
) -> dict:
    can = principal.can
    if not can(Permission.ALUMNI_READ_BASIC):
        raise Forbidden(REASONS[Permission.ALUMNI_READ_BASIC])
    gifts = can(Permission.GIFT_READ)
    if sort not in SORTS or order not in ("asc", "desc"):
        raise BadQuery("Unknown sort or order.")
    if giving_level is not None and giving_level not in GIVING_LEVELS:
        raise BadQuery(f"giving_level must be one of {', '.join(GIVING_LEVELS)}.")
    if donor_status is not None and donor_status not in DONOR_STATUSES:
        raise BadQuery("donor_status must be donor or prospect.")
    if not gifts and (giving_level or donor_status or sort in GIFT_SORTS):
        raise Forbidden(REASONS[Permission.GIFT_READ])

    # alumni_giving is empty for roles without gift access, so the LEFT JOIN is
    # harmless for them; gift columns are dropped below in any case.
    where = """
        WHERE (CAST(:q AS text) IS NULL
               OR a.last_name ILIKE CAST(:q AS text)
               OR a.first_name ILIKE CAST(:q AS text)
               OR a.preferred_name ILIKE CAST(:q AS text)
               OR (a.first_name || ' ' || a.last_name) ILIKE CAST(:q AS text))
          AND (CAST(:class_year AS smallint) IS NULL
               OR a.class_year = CAST(:class_year AS smallint))
          AND (CAST(:level AS text) IS NULL OR g.giving_level = CAST(:level AS text))
          AND (CAST(:donor AS text) IS NULL
               OR (CAST(:donor AS text) = 'donor' AND g.gift_count > 0)
               OR (CAST(:donor AS text) = 'prospect' AND coalesce(g.gift_count, 0) = 0))
    """
    params = {
        "q": f"%{q.strip()}%" if q and q.strip() else None,
        "class_year": class_year,
        "level": giving_level,
        "donor": donor_status,
    }
    base = "FROM alumni_masked a LEFT JOIN alumni_giving g ON g.alumni_id = a.id"
    total = _one(conn, f"SELECT count(*) AS n {base} {where}", **params)["n"]
    order_by = SORTS[sort].format(d=order.upper())
    rows = _rows(
        conn,
        f"""
        SELECT a.id, a.first_name, a.last_name, a.preferred_name, a.class_year, a.school,
               a.degree, a.status, a.employer, a.job_title, a.assigned_officer_id,
               a.city, a.state, a.do_not_call, a.do_not_email,
               g.giving_level, g.lifetime_cents, g.last_gift_date
        {base} {where}
        ORDER BY {order_by}
        LIMIT :limit OFFSET :offset
        """,
        **params,
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    contact = can(Permission.ALUMNI_READ_CONTACT)
    items = []
    for row in rows:
        item = {k: row[k] for k in ("id", "class_year", "school", "degree", "status")}
        item |= {
            "name": _name(row),
            "first_name": row["first_name"],
            "last_name": row["last_name"],
            "employer": row["employer"],
            "job_title": row["job_title"],
            "assigned_officer_id": row["assigned_officer_id"],
        }
        if contact:
            item["location"] = ", ".join(p for p in (row["city"], row["state"]) if p) or None
            item["do_not_call"] = row["do_not_call"]
            item["do_not_email"] = row["do_not_email"]
        else:
            for key in ("location", "do_not_call", "do_not_email"):
                item[key] = restricted(Permission.ALUMNI_READ_CONTACT)
        if gifts:
            item["giving_level"] = row["giving_level"]
            item["lifetime_cents"] = row["lifetime_cents"]
            item["last_gift_date"] = row["last_gift_date"]
        else:
            for key in ("giving_level", "lifetime_cents", "last_gift_date"):
                item[key] = restricted(Permission.GIFT_READ)
        items.append(item)
    return {
        "scope": str(row_scope_for(principal.role)),
        "page": page,
        "page_size": page_size,
        "total": total,
        "items": items,
    }


# ---------------------------------------------------------------- profile


class NotFound(LookupError):
    pass


NOT_FOUND = "No such alumni record, or it is not one you may see."


def alumni_profile(conn: Connection, principal: Principal, alumni_id: int) -> dict:
    can = principal.can
    if not can(Permission.ALUMNI_READ_BASIC):
        raise Forbidden(REASONS[Permission.ALUMNI_READ_BASIC])
    rows = _rows(
        conn,
        """
        SELECT id, first_name, last_name, preferred_name, former_last_name, class_year,
               school, degree, status, assigned_officer_id, employer, job_title,
               record_source, source_updated_on,
               CASE WHEN do_not_email THEN NULL ELSE email END AS email,
               CASE WHEN do_not_call THEN NULL ELSE phone END AS phone,
               address_line1, city, state, postal_code, country, do_not_call, do_not_email
        FROM alumni_masked WHERE id = :id
        """,
        id=alumni_id,
    )
    if not rows:
        raise NotFound(NOT_FOUND)
    r = rows[0]
    profile: dict[str, Any] = {
        "id": r["id"],
        "overview": {
            "name": _name(r),
            **{
                k: r[k]
                for k in (
                    "first_name",
                    "last_name",
                    "preferred_name",
                    "former_last_name",
                    "class_year",
                    "school",
                    "degree",
                    "status",
                    "assigned_officer_id",
                )
            },
        },
        "career": {"employer": r["employer"], "job_title": r["job_title"]},
        "record": {"source": r["record_source"], "updated_on": r["source_updated_on"]},
    }

    if can(Permission.ALUMNI_READ_CONTACT):
        profile["contact"] = {
            "email": r["email"],
            "phone": r["phone"],
            "email_withheld": bool(r["do_not_email"]),
            "phone_withheld": bool(r["do_not_call"]),
            "do_not_call": r["do_not_call"],
            "do_not_email": r["do_not_email"],
            "address": {
                k: r[k] for k in ("address_line1", "city", "state", "postal_code", "country")
            },
        }
    else:
        profile["contact"] = restricted(Permission.ALUMNI_READ_CONTACT)

    gifts: list[dict] = []
    if can(Permission.GIFT_READ):
        summary = _rows(
            conn,
            "SELECT gift_count, lifetime_cents, first_gift_date, last_gift_date, giving_level "
            "FROM alumni_giving WHERE alumni_id = :id",
            id=alumni_id,
        )
        summary_row = summary[0] if summary else {"gift_count": 0, "giving_level": "prospect"}
        summary_row["donor_status"] = "donor" if summary_row["gift_count"] else "prospect"
        gifts = _rows(
            conn,
            "SELECT id, amount_cents, gift_date, fund, appeal FROM gifts "
            "WHERE alumni_id = :id ORDER BY gift_date DESC, id DESC LIMIT 25",
            id=alumni_id,
        )
        pledges = _rows(
            conn,
            "SELECT id, amount_cents, paid_cents, amount_cents - paid_cents AS balance_cents, "
            "fund, pledged_on, due_by, status FROM pledges "
            "WHERE alumni_id = :id ORDER BY pledged_on DESC, id DESC",
            id=alumni_id,
        )
        profile["giving"] = {"summary": summary_row, "gifts": gifts, "pledges": pledges}
    else:
        profile["giving"] = restricted(Permission.GIFT_READ)

    events: list[dict] = []
    if can(Permission.EVENT_READ):
        events = _rows(
            conn,
            "SELECT e.id, e.name, e.event_type, e.event_date, e.location "
            "FROM event_attendance ea JOIN events e ON e.id = ea.event_id "
            "WHERE ea.alumni_id = :id AND ea.attended ORDER BY e.event_date DESC",
            id=alumni_id,
        )
        profile["engagement"] = {"events": events}
    else:
        profile["engagement"] = restricted(Permission.EVENT_READ)

    timeline = [{"kind": "gift", "date": g["gift_date"], "detail": g["fund"]} for g in gifts[:10]]
    timeline += [{"kind": "event", "date": e["event_date"], "detail": e["name"]} for e in events]
    if r["source_updated_on"]:
        timeline.append(
            {"kind": "record_update", "date": r["source_updated_on"], "detail": r["record_source"]}
        )
    timeline.sort(key=lambda item: item["date"], reverse=True)
    activity: dict[str, Any] = {"timeline": timeline[:15]}
    if can(Permission.AUDIT_READ):
        activity["audit"] = _rows(
            conn,
            """
            SELECT id, at, staff_id, role, tool, outcome
            FROM audit_log
            WHERE arguments->>'alumni_id' = CAST(:id AS text)
               OR arguments->>'alumni_id_a' = CAST(:id AS text)
               OR arguments->>'alumni_id_b' = CAST(:id AS text)
            ORDER BY at DESC, id DESC
            LIMIT 10
            """,
            id=alumni_id,
        )
    else:
        activity["audit"] = restricted(Permission.AUDIT_READ)
    profile["activity"] = activity
    return profile


# ---------------------------------------------------------------- my view

ROLE_TITLES = {
    "student_caller": "Student Caller",
    "gift_officer": "Gift Officer",
    "data_steward": "Data Steward",
    "admin": "Administrator",
    "director": "Director",
}

SEEING: list[tuple[str, Permission]] = [
    ("Names, class years, schools and degrees", Permission.ALUMNI_READ_BASIC),
    ("Career and record history", Permission.ALUMNI_READ_BASIC),
    ("Email, phone and address", Permission.ALUMNI_READ_CONTACT),
    ("Contact preferences (do not call, do not email)", Permission.ALUMNI_READ_CONTACT),
    ("Gifts, lifetime giving and giving level", Permission.GIFT_READ),
    ("Pledges", Permission.GIFT_READ),
    ("Events and attendance", Permission.EVENT_READ),
    ("Public policies", Permission.DOCUMENT_READ_PUBLIC),
    ("Staff policies", Permission.DOCUMENT_READ_STAFF),
    ("HR policies", Permission.DOCUMENT_READ_HR),
    ("Audit log", Permission.AUDIT_READ),
    ("Staff accounts", Permission.STAFF_MANAGE),
]
DOING: list[tuple[str, Permission]] = [
    ("Suggest a duplicate merge", Permission.DEDUPE_PROPOSE),
    ("Approve or reject a suggested merge", Permission.DEDUPE_APPROVE),
]
DENIED_REASON: dict[Permission, str] = {
    **REASONS,
    Permission.DOCUMENT_READ_PUBLIC: "Your role cannot read policy documents.",
    Permission.DOCUMENT_READ_STAFF: "Staff policies are for staff roles, not student callers.",
    Permission.DOCUMENT_READ_HR: "HR policies are limited to the administrator and the director.",
    Permission.STAFF_MANAGE: "Only the administrator manages staff accounts.",
    Permission.DEDUPE_APPROVE: "Only data stewards decide merges, never on their own suggestion.",
}
SCOPE_TEXT = {
    RowScope.ALL: "All alumni records.",
    RowScope.ASSIGNED_ONLY: "Only the alumni assigned to you.",
    RowScope.NONE: "No alumni records.",
}


def my_view(principal: Principal) -> dict:
    """What this person can and cannot see or do. Derived from the permission table only."""

    def split(items: list[tuple[str, Permission]]) -> tuple[list, list]:
        yes = [label for label, p in items if principal.can(p)]
        no = [
            {"label": label, "reason": DENIED_REASON[p]}
            for label, p in items
            if not principal.can(p)
        ]
        return yes, no

    can_see, cannot_see = split(SEEING)
    can_do, cannot_do = split(DOING)
    scope = row_scope_for(principal.role)
    role = str(principal.role)
    return {
        "staff_id": principal.staff_id,
        "role": role,
        "role_title": ROLE_TITLES.get(role, role),
        "row_scope": str(scope),
        "rows": SCOPE_TEXT[scope],
        "can_see": can_see,
        "cannot_see": cannot_see,
        "can_do": can_do,
        "cannot_do": cannot_do,
        "never": "Nobody can change alumni or gift records from TrustDesk.",
    }
