"""See the database the way one role sees it.

    python scripts/try_as_role.py --role student_caller --staff-id 9 --show gifts

It opens the same kind of transaction the backend uses, tells Postgres who is
asking, and runs one read. Whatever comes back is what that role is allowed to
see: the row-level security policies do the filtering, not this script.

Needs TRUSTDESK_DATABASE_URL. Staff ids in the generated data are 1 admin,
2-3 data_steward, 4-8 gift_officer, 9-12 student_caller.
"""

from __future__ import annotations

import argparse
import os
import sys

from sqlalchemy import text

from backend.auth.permissions import Role, permissions_for, row_scope_for
from backend.auth.tokens import Principal
from backend.db.session import as_principal, create_db_engine

READS = {
    "alumni": "Alumni rows (names only)",
    "contact": "Alumni contact details, through the masked view",
    "gifts": "Gift records",
    "events": "Events",
    "staff": "Staff accounts",
    "policy_chunks": "Policy document chunks",
}

QUERIES = {
    "alumni": "SELECT id, first_name, last_name, class_year FROM alumni ORDER BY id LIMIT :limit",
    "contact": (
        "SELECT id, first_name, last_name, email, city FROM alumni_masked ORDER BY id LIMIT :limit"
    ),
    "gifts": "SELECT id, alumni_id, amount_cents, gift_date FROM gifts ORDER BY id LIMIT :limit",
    "events": "SELECT id, name, event_type, event_date FROM events ORDER BY id LIMIT :limit",
    "staff": "SELECT id, full_name, role FROM staff_users ORDER BY id LIMIT :limit",
    "policy_chunks": (
        "SELECT chunk_key, tier, heading FROM policy_chunks ORDER BY id LIMIT :limit"
    ),
}

COUNTS = {
    "alumni": "SELECT count(*) FROM alumni",
    "contact": "SELECT count(*) FROM alumni_masked",
    "gifts": "SELECT count(*) FROM gifts",
    "events": "SELECT count(*) FROM events",
    "staff": "SELECT count(*) FROM staff_users",
    "policy_chunks": "SELECT count(*) FROM policy_chunks",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", required=True, choices=[str(r) for r in Role])
    parser.add_argument("--staff-id", type=int, required=True)
    parser.add_argument("--show", required=True, choices=sorted(READS))
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()

    database_url = os.environ.get("TRUSTDESK_DATABASE_URL")
    if not database_url:
        sys.exit("Set TRUSTDESK_DATABASE_URL first.")

    principal = Principal(staff_id=args.staff_id, role=Role(args.role))
    engine = create_db_engine(database_url)

    print(f"Asking as staff {principal.staff_id}, role {principal.role}")
    print(f"  rows allowed: {row_scope_for(principal.role)}")
    print("  permissions: " + (", ".join(sorted(str(p) for p in permissions_for(principal.role)))))
    print(f"\n{READS[args.show]}:")

    with as_principal(engine, principal) as connection:
        total = connection.execute(text(COUNTS[args.show])).scalar_one()
        rows = connection.execute(text(QUERIES[args.show]), {"limit": args.limit}).fetchall()

    if total == 0:
        print("  nothing. Postgres returned no rows for this role.")
    else:
        print(f"  {total} rows visible. First {len(rows)}:")
        for row in rows:
            print("   ", tuple(row))
    engine.dispose()


if __name__ == "__main__":
    main()
