"""Duplicate proposals: a queue of pairs waiting for a data steward's decision.

Revision ID: 0006
Revises: 0005

What this does, in plain words:

- Adds `dedupe_proposals`, one row per pair of alumni records that may be the
  same person. A pair can be proposed once. It starts as `pending` and a data
  steward moves it to `approved` or `rejected`. After that it never changes.
- Approving only records the decision. Nothing here merges or edits alumni rows.
- Each proposal stores a fingerprint of both records, taken by the database when
  the proposal is made. Approval is refused if either record has changed since,
  because the steward would be approving something they did not see.
- Row-level security: gift officers may propose, and see, only pairs where both
  records are assigned to them. Data stewards see and propose any pair, and
  decide, but never on a proposal they made themselves.
- Every proposal and decision writes its own `audit_log` entry from a trigger,
  in the same transaction, so a decision cannot exist without its trail.

Most of these rules are also checked in `backend/dedupe/proposals.py`. They are
repeated here so that a bug in the Python, or a hand-written query, still meets
a refusal from the database.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

APP_ROLE = "trustdesk_app"


def upgrade() -> None:
    op.create_table(
        "dedupe_proposals",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("alumni_id_a", sa.BigInteger, sa.ForeignKey("alumni.id"), nullable=False),
        sa.Column("alumni_id_b", sa.BigInteger, sa.ForeignKey("alumni.id"), nullable=False),
        sa.Column("score", sa.Numeric(6, 2), nullable=False),
        sa.Column(
            "reasons", postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")
        ),
        # Filled by a trigger from the alumni rows themselves, never by the caller.
        sa.Column("fingerprint_a", sa.Text, nullable=False),
        sa.Column("fingerprint_b", sa.Text, nullable=False),
        # Staff ids are not foreign keys, for the same reason as in audit_log: the
        # record of who did what must outlive the staff row.
        sa.Column("proposed_by", sa.BigInteger, nullable=False),
        sa.Column("proposed_by_role", sa.Text, nullable=False),
        sa.Column(
            "proposed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("status", sa.Text, nullable=False, server_default="pending"),
        sa.Column("decided_by", sa.BigInteger),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("decision_note", sa.Text),
        # Smaller id first, so (7, 3) and (3, 7) are the same pair.
        sa.CheckConstraint("alumni_id_a < alumni_id_b", name="ck_dedupe_proposals_order"),
        sa.UniqueConstraint("alumni_id_a", "alumni_id_b", name="uq_dedupe_proposals_pair"),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')", name="ck_dedupe_proposals_status"
        ),
        # A pending proposal has no decider; a decided one has both fields.
        sa.CheckConstraint(
            "(status = 'pending') = (decided_by IS NULL AND decided_at IS NULL)",
            name="ck_dedupe_proposals_decided",
        ),
        # Nobody decides on their own proposal. Holds even for the table owner.
        sa.CheckConstraint(
            "decided_by IS NULL OR decided_by <> proposed_by",
            name="ck_dedupe_proposals_second_person",
        ),
    )
    op.create_index("ix_dedupe_proposals_status", "dedupe_proposals", ["status"])

    # A fingerprint is the md5 of the whole alumni row as text. Any change to any
    # column, including contact details, changes it.
    op.execute(
        sa.text("""
        CREATE FUNCTION td_alumni_fingerprint(alumni_id bigint) RETURNS text
        LANGUAGE sql STABLE AS $$
            SELECT md5(a::text) FROM alumni a WHERE a.id = alumni_id
        $$;
        """)
    )

    # Before insert: the database, not the caller, takes the fingerprints and
    # stamps who proposed it and when. Runs as the caller, so a record the caller
    # cannot see has no fingerprint, and the insert fails.
    op.execute(
        sa.text("""
        CREATE FUNCTION td_dedupe_before_insert() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            NEW.fingerprint_a := td_alumni_fingerprint(NEW.alumni_id_a);
            NEW.fingerprint_b := td_alumni_fingerprint(NEW.alumni_id_b);
            IF NEW.fingerprint_a IS NULL OR NEW.fingerprint_b IS NULL THEN
                RAISE EXCEPTION 'dedupe: record not visible to this caller'
                    USING ERRCODE = '42501';
            END IF;
            NEW.proposed_at := now();
            NEW.status := 'pending';
            NEW.decided_by := NULL;
            NEW.decided_at := NULL;
            NEW.decision_note := NULL;
            RETURN NEW;
        END
        $$;
        """)
    )

    # Before update: only one change is ever allowed, pending to a decision.
    # The table owner bypasses row-level security but not this trigger.
    op.execute(
        sa.text("""
        CREATE FUNCTION td_dedupe_before_update() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF OLD.status <> 'pending' THEN
                RAISE EXCEPTION 'dedupe: proposal % is already decided', OLD.id
                    USING ERRCODE = 'P0001', HINT = 'decided';
            END IF;
            IF NEW.status NOT IN ('approved', 'rejected') THEN
                RAISE EXCEPTION 'dedupe: a decision must be approved or rejected'
                    USING ERRCODE = 'P0001', HINT = 'bad_decision';
            END IF;
            IF NEW.status = 'approved' AND (
                td_alumni_fingerprint(OLD.alumni_id_a) IS DISTINCT FROM OLD.fingerprint_a
                OR td_alumni_fingerprint(OLD.alumni_id_b) IS DISTINCT FROM OLD.fingerprint_b
            ) THEN
                RAISE EXCEPTION 'dedupe: a record changed since proposal % was made', OLD.id
                    USING ERRCODE = 'P0001', HINT = 'stale';
            END IF;
            NEW.decided_at := now();
            RETURN NEW;
        END
        $$;
        """)
    )

    # After insert or update: one audit entry, in the same transaction.
    op.execute(
        sa.text("""
        CREATE FUNCTION td_dedupe_audit() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            INSERT INTO audit_log (staff_id, role, tool, arguments, outcome, row_count, detail)
            VALUES (
                td_staff_id(),
                td_role(),
                CASE WHEN TG_OP = 'INSERT' THEN 'dedupe.propose'
                     WHEN NEW.status = 'approved' THEN 'dedupe.approve'
                     ELSE 'dedupe.reject' END,
                jsonb_build_object(
                    'proposal_id', NEW.id,
                    'alumni_id_a', NEW.alumni_id_a,
                    'alumni_id_b', NEW.alumni_id_b
                ),
                'allowed',
                1,
                NEW.decision_note
            );
            RETURN NULL;
        END
        $$;
        """)
    )

    op.execute(
        sa.text("""
        CREATE TRIGGER dedupe_before_insert BEFORE INSERT ON dedupe_proposals
        FOR EACH ROW EXECUTE FUNCTION td_dedupe_before_insert();
        CREATE TRIGGER dedupe_before_update BEFORE UPDATE ON dedupe_proposals
        FOR EACH ROW EXECUTE FUNCTION td_dedupe_before_update();
        CREATE TRIGGER dedupe_audit AFTER INSERT OR UPDATE ON dedupe_proposals
        FOR EACH ROW EXECUTE FUNCTION td_dedupe_audit();
        """)
    )

    # Grants: read, add, and change only the decision columns. No DELETE, so a
    # proposal cannot be removed to hide it.
    op.execute(sa.text(f"GRANT SELECT, INSERT ON dedupe_proposals TO {APP_ROLE}"))
    op.execute(
        sa.text(
            f"GRANT UPDATE (status, decided_by, decision_note) ON dedupe_proposals TO {APP_ROLE}"
        )
    )
    op.execute(sa.text("ALTER TABLE dedupe_proposals ENABLE ROW LEVEL SECURITY"))

    # Both records belong to the calling gift officer.
    both_mine = """
        EXISTS (SELECT 1 FROM alumni a
                WHERE a.id = alumni_id_a AND a.assigned_officer_id = td_staff_id())
        AND EXISTS (SELECT 1 FROM alumni b
                    WHERE b.id = alumni_id_b AND b.assigned_officer_id = td_staff_id())
    """
    op.execute(
        sa.text(f"""
        CREATE POLICY dedupe_proposals_read ON dedupe_proposals FOR SELECT USING (
            td_role() = 'data_steward'
            OR (td_role() = 'gift_officer' AND {both_mine})
        );
        """)
    )
    op.execute(
        sa.text(f"""
        CREATE POLICY dedupe_proposals_insert ON dedupe_proposals FOR INSERT WITH CHECK (
            proposed_by = td_staff_id()
            AND proposed_by_role = td_role()
            AND (
                td_role() = 'data_steward'
                OR (td_role() = 'gift_officer' AND {both_mine})
            )
        );
        """)
    )
    op.execute(
        sa.text("""
        CREATE POLICY dedupe_proposals_decide ON dedupe_proposals FOR UPDATE
        USING (td_role() = 'data_steward')
        WITH CHECK (
            td_role() = 'data_steward'
            AND decided_by = td_staff_id()
            AND proposed_by <> td_staff_id()
        );
        """)
    )


def downgrade() -> None:
    for policy in ("dedupe_proposals_decide", "dedupe_proposals_insert", "dedupe_proposals_read"):
        op.execute(sa.text(f"DROP POLICY IF EXISTS {policy} ON dedupe_proposals"))
    op.execute(sa.text(f"REVOKE ALL ON dedupe_proposals FROM {APP_ROLE}"))
    op.drop_table("dedupe_proposals")
    for function in (
        "td_dedupe_audit()",
        "td_dedupe_before_update()",
        "td_dedupe_before_insert()",
        "td_alumni_fingerprint(bigint)",
    ):
        op.execute(sa.text(f"DROP FUNCTION IF EXISTS {function}"))
