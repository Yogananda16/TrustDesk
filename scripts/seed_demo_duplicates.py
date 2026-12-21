"""Set up the duplicate work queue for a hands-on demo.

    python scripts/seed_demo_duplicates.py

The generated data leaves every duplicate record unassigned, so a gift officer's
row-level security (rightly) hides them and nobody could suggest a merge. This
puts five known duplicate records into Daniel Rivera's portfolio, then has Daniel
suggest three merges, so the data steward finds a real queue to work through.
The two left over are for you to suggest by hand.

It changes only who a record is assigned to, never a name, gift or contact detail.
Run it after `python -m data.generators --load --replace`, from the repo root.
Like the generator, it reads the database address from `.env`
(TRUSTDESK_DATABASE_URL, or else the POSTGRES_* values on localhost). Safe to
run twice.
"""

from __future__ import annotations

import os
import sys

from dotenv import dotenv_values
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from backend.auth.permissions import Role
from backend.auth.tokens import Principal
from backend.core.config import get_settings
from backend.db.session import create_db_engine
from backend.dedupe import proposals

OFFICER = 4  # Daniel Rivera
# (original, duplicate): the original is already Daniel's.
PAIRS = [(546, 298), (3272, 987), (808, 1040), (4690, 1650), (2917, 201)]
SUGGEST_NOW = PAIRS[:3]


def database_url() -> str | None:
    """The same address the generator and migrations use: TRUSTDESK_DATABASE_URL from
    the environment or `.env`, else one built from the POSTGRES_* values in `.env`."""
    url = get_settings().database_url
    if url:
        return url
    values = {**dotenv_values(".env"), **os.environ}
    user, password, db = (
        values.get(k) for k in ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB")
    )
    if not (user and password and db):
        return None
    port = values.get("POSTGRES_PORT") or "5432"
    return f"postgresql://{user}:{password}@localhost:{port}/{db}"


def main() -> None:
    url = database_url()
    if not url:
        sys.exit(
            "No database settings found. Run this from the repo folder that has your .env file."
        )
    engine = create_db_engine(url)
    try:
        with engine.begin() as connection:
            for _, duplicate in PAIRS:
                connection.execute(
                    text("UPDATE alumni SET assigned_officer_id = :o WHERE id = :d"),
                    {"o": OFFICER, "d": duplicate},
                )
    except OperationalError:
        sys.exit(
            "Could not reach the database. Start it first "
            "(docker compose -f docker/compose.yml --env-file .env up -d db) and try again."
        )
    daniel = Principal(staff_id=OFFICER, role=Role.GIFT_OFFICER)
    for a, b in SUGGEST_NOW:
        try:
            proposals.propose(engine, daniel, a, b)
        except proposals.ProposalError as error:
            print(f"Skipped one pair: {error}")
    print("Done. Daniel has three suggestions waiting for Priya.")


if __name__ == "__main__":
    main()
