"""Who may do what.

Deny by default: a role has nothing except the permissions listed for it here.
Adding a role without a line in ROLE_PERMISSIONS gives that role no access at all.

This module is the single place that answers "may this role do this?". Phase 2's
later work (row-level security in the database) enforces the same decisions a
second time, in Postgres, so a bug here is not enough to leak data.
"""

from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    """The staff roles. These match the `role` column on `staff_users`."""

    STUDENT_CALLER = "student_caller"
    GIFT_OFFICER = "gift_officer"
    DATA_STEWARD = "data_steward"
    ADMIN = "admin"
    DIRECTOR = "director"


class Permission(StrEnum):
    """One permission per thing a caller might want to do.

    Permissions are read-only on purpose. Nothing in TrustDesk writes alumni data:
    a merge can only be *proposed*, and a person approves it (Phase 5).
    """

    # Alumni records
    ALUMNI_READ_BASIC = "alumni.read_basic"  # name, class year, school, contact status
    ALUMNI_READ_CONTACT = "alumni.read_contact"  # email, phone, postal address
    # Gifts
    GIFT_READ = "gift.read"
    # Events
    EVENT_READ = "event.read"
    # Policy documents, one permission per tier
    DOCUMENT_READ_PUBLIC = "document.read_public"
    DOCUMENT_READ_STAFF = "document.read_staff"
    DOCUMENT_READ_HR = "document.read_hr"
    # Duplicate handling
    DEDUPE_PROPOSE = "dedupe.propose"  # suggest a merge for a person to review
    DEDUPE_APPROVE = "dedupe.approve"  # accept or reject a proposed merge
    # Administration
    STAFF_MANAGE = "staff.manage"
    AUDIT_READ = "audit.read"


class RowScope(StrEnum):
    """Which alumni rows a role may see at all, before any column rules apply."""

    ALL = "all"
    ASSIGNED_ONLY = "assigned_only"  # only alumni assigned to this staff member
    NONE = "none"


# Deny by default: every role's full list of permissions, written out.
ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    # Student callers phone alumni. They need to know who they are calling,
    # and nothing about money.
    Role.STUDENT_CALLER: frozenset(
        {
            Permission.ALUMNI_READ_BASIC,
            Permission.EVENT_READ,
            Permission.DOCUMENT_READ_PUBLIC,
        }
    ),
    # Gift officers manage their own portfolio of alumni, and see giving for it.
    Role.GIFT_OFFICER: frozenset(
        {
            Permission.ALUMNI_READ_BASIC,
            Permission.ALUMNI_READ_CONTACT,
            Permission.GIFT_READ,
            Permission.EVENT_READ,
            Permission.DOCUMENT_READ_PUBLIC,
            Permission.DOCUMENT_READ_STAFF,
            Permission.DEDUPE_PROPOSE,
        }
    ),
    # Data stewards keep the database clean, so they see every alumni record and
    # decide on proposed merges.
    Role.DATA_STEWARD: frozenset(
        {
            Permission.ALUMNI_READ_BASIC,
            Permission.ALUMNI_READ_CONTACT,
            Permission.GIFT_READ,
            Permission.EVENT_READ,
            Permission.DOCUMENT_READ_PUBLIC,
            Permission.DOCUMENT_READ_STAFF,
            Permission.DEDUPE_PROPOSE,
            Permission.DEDUPE_APPROVE,
        }
    ),
    # Admins run the system and stand in for HR in this fictional office. They
    # deliberately do NOT get donor financial data: managing accounts does not
    # require reading gifts.
    Role.ADMIN: frozenset(
        {
            Permission.ALUMNI_READ_BASIC,
            Permission.DOCUMENT_READ_PUBLIC,
            Permission.DOCUMENT_READ_STAFF,
            Permission.DOCUMENT_READ_HR,
            Permission.STAFF_MANAGE,
            Permission.AUDIT_READ,
        }
    ),
    # The director oversees the office, so she reads everything: every alumni
    # record with contact details, all giving, events, every document tier, and
    # the audit log. She changes nothing: no duplicate proposals or decisions, and
    # no account management. Seeing everything and deciding nothing keeps one
    # person from both reviewing and acting on the same data (decision 0022).
    Role.DIRECTOR: frozenset(
        {
            Permission.ALUMNI_READ_BASIC,
            Permission.ALUMNI_READ_CONTACT,
            Permission.GIFT_READ,
            Permission.EVENT_READ,
            Permission.DOCUMENT_READ_PUBLIC,
            Permission.DOCUMENT_READ_STAFF,
            Permission.DOCUMENT_READ_HR,
            Permission.AUDIT_READ,
        }
    ),
}

ROLE_ROW_SCOPE: dict[Role, RowScope] = {
    Role.STUDENT_CALLER: RowScope.ALL,
    Role.GIFT_OFFICER: RowScope.ASSIGNED_ONLY,
    Role.DATA_STEWARD: RowScope.ALL,
    Role.ADMIN: RowScope.ALL,
    Role.DIRECTOR: RowScope.ALL,
}

# Which permission a document tier needs. `data/policies/` holds the documents and
# their tiers; a test checks that the two agree.
DOCUMENT_TIER_PERMISSION: dict[str, Permission] = {
    "public": Permission.DOCUMENT_READ_PUBLIC,
    "staff": Permission.DOCUMENT_READ_STAFF,
    "hr_only": Permission.DOCUMENT_READ_HR,
}

# Fields on an alumni record that need ALUMNI_READ_CONTACT. Everything a role may
# not read is masked rather than hidden, so a caller can tell a field exists.
CONTACT_FIELDS = frozenset({"email", "phone", "address_line1", "city", "state", "postal_code"})


def permissions_for(role: Role | str) -> frozenset[Permission]:
    """Every permission a role has. An unknown role gets nothing."""
    try:
        return ROLE_PERMISSIONS[Role(role)]
    except ValueError:
        return frozenset()


def row_scope_for(role: Role | str) -> RowScope:
    """Which alumni rows a role may see. An unknown role sees none."""
    try:
        return ROLE_ROW_SCOPE[Role(role)]
    except ValueError:
        return RowScope.NONE


def has_permission(role: Role | str, permission: Permission) -> bool:
    return permission in permissions_for(role)


def can_read_tier(role: Role | str, tier: str) -> bool:
    """May this role read policy documents in this tier? An unknown tier is denied."""
    permission = DOCUMENT_TIER_PERMISSION.get(tier)
    return permission is not None and has_permission(role, permission)
