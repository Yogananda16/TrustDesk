"""Set up the duplicate work queue for a hands-on demo.

    python scripts/seed_demo_duplicates.py

The generated data leaves every duplicate record unassigned, so a gift officer's
row-level security (rightly) hides them and nobody could suggest a merge. This
puts five known duplicate records into Daniel Rivera's portfolio, then has Daniel
suggest three merges, so the data steward finds a real queue to work through.
The two left over are for you to suggest by hand.

It changes only who a record is assigned to, never a name, gift or contact detail.
Run it after `python -m data.generators --load --replace`. Needs
TRUSTDESK_DATABASE_URL as the database owner. Safe to run twice.
"""

from __future__ import annotations

import os
import sys

from sqlalchemy import text

from backend.auth.permissions import Role
from backend.auth.tokens import Principal
from backend.db.session import create_db_engine
from backend.dedupe import proposals

OFFICER = 4  # Daniel Rivera
# (original, duplicate): the original is already Daniel's.
PAIRS = [(546, 298), (3272, 987), (808, 1040), (4690, 1650), (2917, 201)]
SUGGEST_NOW = PAIRS[:3]


def main() -> None:
    url = os.environ.get("TRUSTDESK_DATABASE_URL")
    if not url:
        sys.exit("Set TRUSTDESK_DATABASE_URL first.")
    engine = create_db_engine(url)
    with engine.begin() as connection:
        for _, duplicate in PAIRS:
            connection.execute(
                text("UPDATE alumni SET assigned_officer_id = :o WHERE id = :d"),
                {"o": OFFICER, "d": duplicate},
            )
    daniel = Principal(staff_id=OFFICER, role=Role.GIFT_OFFICER)
    for a, b in SUGGEST_NOW:
        try:
            proposals.propose(engine, daniel, a, b)
        except proposals.ProposalError as error:
            print(f"{a} and {b}: {error}")
    print("Done. Daniel has three suggestions waiting for Priya.")


if __name__ == "__main__":
    main()
