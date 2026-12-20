"""The policy_chunks table: migration, ingest, and the database-side tier rule."""

import pytest
from sqlalchemy import text

from backend.auth.permissions import Role
from backend.auth.tokens import Principal
from backend.db.session import as_audit_writer, as_principal
from backend.rag.ingest import build_chunks, ingest
from data.policies.loader import TIER_ROLES


def principal(role: str) -> Principal:
    return Principal(staff_id=1, role=Role(role))


@pytest.fixture
def loaded(migrated):
    ingest(migrated)
    return migrated


def visible_tiers(engine, role):
    with as_principal(engine, principal(role)) as conn:
        return {r[0] for r in conn.execute(text("SELECT DISTINCT tier FROM policy_chunks"))}


def test_ingest_loads_every_chunk_and_is_repeatable(migrated):
    expected = len(build_chunks())
    assert ingest(migrated) == expected
    assert ingest(migrated) == expected  # a second run replaces, never duplicates
    with migrated.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM policy_chunks")).scalar() == expected


@pytest.mark.parametrize("role", [r.value for r in Role])
def test_each_role_sees_exactly_the_tiers_the_policy_table_allows(loaded, role):
    allowed = {tier for tier, roles in TIER_ROLES.items() if role in roles}
    assert visible_tiers(loaded, role) == allowed


def test_no_role_set_sees_nothing(loaded):
    with loaded.connect() as conn:
        conn.execute(text("SET LOCAL ROLE trustdesk_app"))
        assert conn.execute(text("SELECT count(*) FROM policy_chunks")).scalar() == 0


def test_app_role_cannot_change_chunks(loaded):
    for statement in (
        "DELETE FROM policy_chunks",
        "UPDATE policy_chunks SET tier = 'public'",
        "INSERT INTO policy_chunks (chunk_key) VALUES ('x')",
    ):
        with pytest.raises(Exception, match="permission denied"):
            with as_audit_writer(loaded, principal("admin")) as conn:  # writable transaction
                conn.execute(text(statement))


def test_keyword_column_is_filled_by_the_database(loaded):
    with loaded.connect() as conn:
        n = conn.execute(
            text("SELECT count(*) FROM policy_chunks WHERE tsv @@ to_tsquery('english', 'opt')")
        ).scalar()
    assert n > 0
