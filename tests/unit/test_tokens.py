"""Token signing and verification, including tokens someone has tampered with."""

import json
from base64 import urlsafe_b64encode
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from backend.auth.permissions import Permission, Role
from backend.auth.tokens import TokenError, check_secret, issue_token, verify_token

SECRET = "test-secret-not-used-anywhere-else"


def test_a_token_round_trips():
    principal = verify_token(issue_token(7, Role.DATA_STEWARD, SECRET), SECRET)
    assert principal.staff_id == 7
    assert principal.role is Role.DATA_STEWARD
    assert principal.can(Permission.GIFT_READ)
    assert not principal.can(Permission.DOCUMENT_READ_HR)


def test_a_token_signed_with_another_secret_is_rejected():
    token = issue_token(7, Role.ADMIN, "a-completely-different-secret-of-ample-length")
    with pytest.raises(TokenError):
        verify_token(token, SECRET)


def test_an_edited_token_is_rejected():
    token = issue_token(7, Role.STUDENT_CALLER, SECRET)
    header, payload, signature = token.split(".")
    claims = jwt.decode(token, SECRET, algorithms=["HS256"], issuer="trustdesk")
    claims["role"] = "admin"
    edited = urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    with pytest.raises(TokenError):
        verify_token(f"{header}.{edited}.{signature}", SECRET)


@pytest.mark.filterwarnings("ignore::jwt.warnings.InsecureKeyLengthWarning")
def test_an_unsigned_token_is_rejected():
    """A classic attack: claim the algorithm is 'none' so no signature is needed."""
    claims = {
        "sub": "1",
        "role": "admin",
        "iss": "trustdesk",
        "iat": datetime.now(UTC),
        "exp": datetime.now(UTC) + timedelta(hours=1),
    }
    with pytest.raises(TokenError):
        verify_token(jwt.encode(claims, key="", algorithm="none"), SECRET)


def test_an_expired_token_is_rejected():
    token = issue_token(
        7,
        Role.ADMIN,
        SECRET,
        lifetime=timedelta(hours=1),
        now=datetime.now(UTC) - timedelta(days=2),
    )
    with pytest.raises(TokenError, match="expired"):
        verify_token(token, SECRET)


def test_a_token_from_another_system_is_rejected():
    claims = {
        "sub": "1",
        "role": "admin",
        "iss": "somewhere-else",
        "iat": datetime.now(UTC),
        "exp": datetime.now(UTC) + timedelta(hours=1),
    }
    with pytest.raises(TokenError):
        verify_token(jwt.encode(claims, SECRET, algorithm="HS256"), SECRET)


@pytest.mark.parametrize("bad", ["", "not-a-token", "a.b.c"])
def test_rubbish_is_rejected(bad):
    with pytest.raises(TokenError):
        verify_token(bad, SECRET)


@pytest.mark.parametrize("value", ["0", "-3", "abc", None])
def test_a_token_without_a_real_staff_id_is_rejected(value):
    claims = {
        "sub": value,
        "role": "admin",
        "iss": "trustdesk",
        "iat": datetime.now(UTC),
        "exp": datetime.now(UTC) + timedelta(hours=1),
    }
    with pytest.raises(TokenError):
        verify_token(jwt.encode(claims, SECRET, algorithm="HS256"), SECRET)


def test_a_token_naming_an_unknown_role_is_rejected():
    claims = {
        "sub": "1",
        "role": "superuser",
        "iss": "trustdesk",
        "iat": datetime.now(UTC),
        "exp": datetime.now(UTC) + timedelta(hours=1),
    }
    with pytest.raises(TokenError):
        verify_token(jwt.encode(claims, SECRET, algorithm="HS256"), SECRET)


def test_an_unknown_role_cannot_be_signed():
    with pytest.raises(ValueError):
        issue_token(1, "superuser", SECRET)


def test_a_missing_secret_is_refused_everywhere():
    for environment in ("local", "production"):
        with pytest.raises(TokenError, match="TRUSTDESK_JWT_SECRET"):
            check_secret(None, environment)


def test_the_example_secret_is_refused_outside_local_development():
    assert check_secret("change-me-locally", "local") == "change-me-locally"
    with pytest.raises(TokenError, match="placeholder"):
        check_secret("change-me-locally", "production")
    long_enough = "x" * 32
    assert check_secret(long_enough, "production") == long_enough


def test_a_short_secret_is_refused_outside_local_development():
    assert check_secret("short", "local") == "short"
    with pytest.raises(TokenError, match="at least 32 bytes"):
        check_secret("short", "production")
