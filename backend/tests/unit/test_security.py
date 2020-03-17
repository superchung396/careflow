import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.config import Settings
from app.errors import AuthenticationError
from app.models.user import Role
from app.permissions import ROLE_PERMISSIONS, Permission, has_permission, permissions_for
from app.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)

SETTINGS = Settings(jwt_secret="unit-test-secret-" + "x" * 32)


def test_password_hash_roundtrip():
    hashed = hash_password("Correct-Horse-42", rounds=4)
    assert hashed != "Correct-Horse-42"
    assert verify_password("Correct-Horse-42", hashed)
    assert not verify_password("wrong-password", hashed)


def test_verify_without_hash_is_false():
    assert verify_password("anything", None) is False


def test_overlong_password_rejected():
    with pytest.raises(ValueError):
        hash_password("a" * 73, rounds=4)
    assert verify_password("a" * 73, hash_password("a" * 72, rounds=4)) is False


def test_token_roundtrip():
    uid = uuid.uuid4()
    token, ttl = create_access_token(uid, "coordinator", SETTINGS)
    assert ttl == SETTINGS.access_token_minutes * 60
    claims = decode_access_token(token, SETTINGS)
    assert claims.user_id == uid
    assert claims.role == "coordinator"


def test_expired_token_rejected():
    past = datetime.now(UTC) - timedelta(days=2)
    token, _ = create_access_token(uuid.uuid4(), "admin", SETTINGS, now=past)
    with pytest.raises(AuthenticationError, match="expired"):
        decode_access_token(token, SETTINGS)


def test_token_signed_with_other_secret_rejected():
    other = Settings(jwt_secret="another-secret-" + "y" * 32)
    token, _ = create_access_token(uuid.uuid4(), "admin", other)
    with pytest.raises(AuthenticationError, match="Invalid"):
        decode_access_token(token, SETTINGS)


def test_alg_none_token_rejected():
    token = jwt.encode(
        {"sub": str(uuid.uuid4()), "exp": 9999999999, "iat": 1, "iss": "careflow"},
        key=None,
        algorithm="none",
    )
    with pytest.raises(AuthenticationError):
        decode_access_token(token, SETTINGS)


def test_token_missing_subject_rejected():
    token = jwt.encode(
        {"exp": 9999999999, "iat": 1, "iss": "careflow"}, SETTINGS.jwt_secret, algorithm="HS256"
    )
    with pytest.raises(AuthenticationError):
        decode_access_token(token, SETTINGS)


@pytest.mark.parametrize(
    ("role", "permission", "expected"),
    [
        (Role.ADMIN, Permission.AUDIT_READ, True),
        (Role.COORDINATOR, Permission.AUDIT_READ, False),
        (Role.CLINICIAN, Permission.AUDIT_READ, False),
        (Role.COORDINATOR, Permission.APPOINTMENT_BOOK, True),
        (Role.CLINICIAN, Permission.APPOINTMENT_BOOK, False),
        (Role.CLINICIAN, Permission.REFERRAL_COMPLETE, True),
        (Role.COORDINATOR, Permission.REFERRAL_COMPLETE, False),
        (Role.CLINICIAN, Permission.PATIENT_WRITE, False),
    ],
)
def test_role_permission_matrix(role, permission, expected):
    assert has_permission(role, permission) is expected


def test_every_permission_is_mapped_and_admin_has_all():
    assert set(ROLE_PERMISSIONS) == set(Permission)
    assert len(permissions_for(Role.ADMIN)) == len(Permission)
