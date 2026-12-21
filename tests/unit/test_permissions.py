"""The permission table itself: deny by default, and no accidental escalation."""

import pytest

from backend.auth.permissions import (
    CONTACT_FIELDS,
    DOCUMENT_TIER_PERMISSION,
    ROLE_PERMISSIONS,
    ROLE_ROW_SCOPE,
    Permission,
    Role,
    RowScope,
    can_read_tier,
    has_permission,
    permissions_for,
    row_scope_for,
)
from data.policies.loader import TIER_ROLES


def test_every_role_has_an_explicit_entry():
    assert set(ROLE_PERMISSIONS) == set(Role)
    assert set(ROLE_ROW_SCOPE) == set(Role)


def test_an_unknown_role_gets_nothing():
    assert permissions_for("auditor") == frozenset()
    assert row_scope_for("auditor") is RowScope.NONE
    assert not has_permission("auditor", Permission.ALUMNI_READ_BASIC)
    assert not can_read_tier("auditor", "public")


def test_an_unknown_document_tier_is_denied():
    for role in Role:
        assert not can_read_tier(role, "secret")
        assert not can_read_tier(role, "")


def test_student_callers_cannot_see_money_or_contact_details():
    denied = {
        Permission.GIFT_READ,
        Permission.ALUMNI_READ_CONTACT,
        Permission.DOCUMENT_READ_STAFF,
        Permission.DOCUMENT_READ_HR,
        Permission.DEDUPE_PROPOSE,
        Permission.DEDUPE_APPROVE,
        Permission.STAFF_MANAGE,
        Permission.AUDIT_READ,
    }
    assert not denied & permissions_for(Role.STUDENT_CALLER)


def test_only_admins_and_the_director_read_hr_documents():
    for role in Role:
        assert can_read_tier(role, "hr_only") == (role in {Role.ADMIN, Role.DIRECTOR})


def test_admins_cannot_read_donor_giving():
    """Running the system does not require seeing how much people gave."""
    assert not has_permission(Role.ADMIN, Permission.GIFT_READ)


def test_only_stewards_approve_merges():
    for role in Role:
        assert has_permission(role, Permission.DEDUPE_APPROVE) == (role is Role.DATA_STEWARD)


def test_gift_officers_see_only_their_own_alumni():
    assert row_scope_for(Role.GIFT_OFFICER) is RowScope.ASSIGNED_ONLY
    assert row_scope_for(Role.DATA_STEWARD) is RowScope.ALL


def test_no_permission_is_defined_but_unused():
    granted = set().union(*ROLE_PERMISSIONS.values())
    assert granted == set(Permission), f"unused permissions: {set(Permission) - granted}"


def test_no_role_may_write_alumni_data():
    assert not [
        p for p in Permission if any(w in p for w in ("write", "update", "delete", "merge"))
    ]


def test_permissions_match_the_document_tiers_on_disk():
    assert set(DOCUMENT_TIER_PERMISSION) == set(TIER_ROLES)
    for tier, allowed_roles in TIER_ROLES.items():
        for role in Role:
            assert can_read_tier(role, tier) == (str(role) in allowed_roles), (role, tier)


@pytest.mark.parametrize("field", sorted(CONTACT_FIELDS))
def test_contact_fields_are_the_ones_a_student_caller_must_not_see(field):
    assert field in {"email", "phone", "address_line1", "city", "state", "postal_code"}


def test_the_director_reads_everything_about_alumni_and_documents():
    read = {
        Permission.ALUMNI_READ_BASIC,
        Permission.ALUMNI_READ_CONTACT,
        Permission.GIFT_READ,
        Permission.EVENT_READ,
        Permission.DOCUMENT_READ_PUBLIC,
        Permission.DOCUMENT_READ_STAFF,
        Permission.DOCUMENT_READ_HR,
        Permission.AUDIT_READ,
    }
    assert permissions_for(Role.DIRECTOR) == read
    assert row_scope_for(Role.DIRECTOR) is RowScope.ALL


def test_the_director_cannot_propose_decide_or_manage_accounts():
    for permission in (
        Permission.DEDUPE_PROPOSE,
        Permission.DEDUPE_APPROVE,
        Permission.STAFF_MANAGE,
    ):
        assert not has_permission(Role.DIRECTOR, permission), permission


def test_adding_the_director_left_every_other_role_unchanged():
    """The exact lists from before the director existed (decision 0022)."""
    before = {
        Role.STUDENT_CALLER: {"alumni.read_basic", "event.read", "document.read_public"},
        Role.GIFT_OFFICER: {
            "alumni.read_basic",
            "alumni.read_contact",
            "gift.read",
            "event.read",
            "document.read_public",
            "document.read_staff",
            "dedupe.propose",
        },
        Role.DATA_STEWARD: {
            "alumni.read_basic",
            "alumni.read_contact",
            "gift.read",
            "event.read",
            "document.read_public",
            "document.read_staff",
            "dedupe.propose",
            "dedupe.approve",
        },
        Role.ADMIN: {
            "alumni.read_basic",
            "document.read_public",
            "document.read_staff",
            "document.read_hr",
            "staff.manage",
            "audit.read",
        },
    }
    for role, expected in before.items():
        assert {str(p) for p in permissions_for(role)} == expected, role
