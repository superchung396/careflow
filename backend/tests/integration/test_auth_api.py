from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.models.audit import AuditLog
from app.models.user import Role
from tests.conftest import TEST_PASSWORD


def test_login_success_returns_token_and_permissions(client, coordinator, db):
    resp = client.post(
        "/api/v1/auth/login", json={"email": coordinator.email, "password": TEST_PASSWORD}
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["role"] == "coordinator"
    assert "referral:create" in body["permissions"]
    assert "audit:read" not in body["permissions"]
    assert "hashed_password" not in body["user"]

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json()["user"]["email"] == coordinator.email

    actions = db.scalars(select(AuditLog.action).where(AuditLog.actor_id == coordinator.id))
    assert "auth.login" in list(actions)


def test_login_is_case_insensitive_on_email(client, coordinator):
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": coordinator.email.upper(), "password": TEST_PASSWORD},
    )
    assert resp.status_code == 200


def test_login_wrong_password_is_401_and_audited(client, coordinator, db):
    resp = client.post("/api/v1/auth/login", json={"email": coordinator.email, "password": "nope"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"
    failed = db.scalars(select(AuditLog).where(AuditLog.action == "auth.login_failed")).all()
    assert any(a.entity_id == str(coordinator.id) for a in failed)


def test_login_unknown_user_gives_same_error(client):
    resp = client.post(
        "/api/v1/auth/login", json={"email": "ghost@careflow.example", "password": "whatever"}
    )
    assert resp.status_code == 401
    assert resp.json()["error"]["message"] == "Invalid email or password"


def test_inactive_user_cannot_login_or_use_token(client, make_user, auth_headers):
    user = make_user(Role.COORDINATOR, is_active=False)
    resp = client.post("/api/v1/auth/login", json={"email": user.email, "password": TEST_PASSWORD})
    assert resp.status_code == 401
    assert client.get("/api/v1/auth/me", headers=auth_headers(user)).status_code == 401


def test_missing_and_garbage_tokens_rejected(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    resp = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert resp.status_code == 401


def test_admin_can_create_user_and_others_cannot(client, admin, coordinator, auth_headers):
    payload = {
        "email": "New.Clinician@Careflow.example",
        "full_name": "Dr. New",
        "role": "clinician",
        "specialty": "Dermatology",
        "password": "Very-Strong-Pass-1",
    }
    forbidden = client.post("/api/v1/users", json=payload, headers=auth_headers(coordinator))
    assert forbidden.status_code == 403

    created = client.post("/api/v1/users", json=payload, headers=auth_headers(admin))
    assert created.status_code == 201, created.text
    assert created.json()["email"] == "new.clinician@careflow.example"

    dup = client.post("/api/v1/users", json=payload, headers=auth_headers(admin))
    assert dup.status_code == 409


def test_weak_password_rejected(client, admin, auth_headers):
    payload = {
        "email": "weak@careflow.example",
        "full_name": "Weak",
        "role": "coordinator",
        "password": "alllowercaseletters",
    }
    resp = client.post("/api/v1/users", json=payload, headers=auth_headers(admin))
    assert resp.status_code == 422


def test_admin_cannot_deactivate_self(client, admin, auth_headers):
    resp = client.patch(
        f"/api/v1/users/{admin.id}", json={"is_active": False}, headers=auth_headers(admin)
    )
    assert resp.status_code == 422


def test_directory_filters_by_role(client, coordinator, clinician, auth_headers):
    resp = client.get(
        "/api/v1/users/directory", params={"role": "clinician"}, headers=auth_headers(coordinator)
    )
    assert resp.status_code == 200
    ids = [u["id"] for u in resp.json()]
    assert str(clinician.id) in ids
    assert str(coordinator.id) not in ids


def test_audit_log_is_append_only(db, coordinator):
    db.add(AuditLog(actor_id=coordinator.id, action="x", entity_type="test"))
    db.flush()
    nested = db.begin_nested()
    try:
        db.execute(text("UPDATE audit_log SET action = 'tampered'"))
        raised = False
    except DBAPIError:
        raised = True
    nested.rollback()
    assert raised, "UPDATE on audit_log should be rejected by trigger"

    nested = db.begin_nested()
    try:
        db.execute(text("DELETE FROM audit_log"))
        raised = False
    except DBAPIError:
        raised = True
    nested.rollback()
    assert raised, "DELETE on audit_log should be rejected by trigger"


def test_repeated_failures_are_throttled_then_success_blocked_too(client, make_user):
    user = make_user(Role.COORDINATOR)
    for _ in range(5):
        resp = client.post("/api/v1/auth/login", json={"email": user.email, "password": "bad"})
        assert resp.status_code == 401
    blocked = client.post("/api/v1/auth/login", json={"email": user.email, "password": "bad"})
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"] == "300"
    # Even the right password is refused while throttled.
    ok_pw = client.post("/api/v1/auth/login", json={"email": user.email, "password": TEST_PASSWORD})
    assert ok_pw.status_code == 429


def test_throttle_is_per_account_pair(client, make_user):
    victim, other = make_user(Role.COORDINATOR), make_user(Role.COORDINATOR)
    for _ in range(5):
        client.post("/api/v1/auth/login", json={"email": victim.email, "password": "bad"})
    resp = client.post("/api/v1/auth/login", json={"email": other.email, "password": TEST_PASSWORD})
    assert resp.status_code == 200


def test_failed_login_audit_does_not_store_raw_email(client, db):
    client.post("/api/v1/auth/login", json={"email": "nobody@careflow.example", "password": "x"})
    entry = db.scalar(select(AuditLog).where(AuditLog.action == "auth.login_failed"))
    assert "nobody" not in str(entry.details)
    assert len(entry.details["email_fp"]) == 24
