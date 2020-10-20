import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_liveness_returns_version_and_security_headers():
    client = TestClient(create_app())
    resp = client.get("/health/live")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert len(resp.headers["X-Request-ID"]) >= 8


def test_request_id_is_propagated_when_safe():
    client = TestClient(create_app())
    resp = client.get("/health/live", headers={"X-Request-ID": "abc12345-req"})
    assert resp.headers["X-Request-ID"] == "abc12345-req"


def test_unsafe_request_id_is_replaced():
    client = TestClient(create_app())
    resp = client.get("/health/live", headers={"X-Request-ID": "<script>"})
    assert resp.headers["X-Request-ID"] != "<script>"


def test_production_rejects_insecure_secret():
    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings(env="production")


def test_production_accepts_strong_secret():
    s = Settings(env="production", jwt_secret="x" * 40)
    assert s.env == "production"


def test_stale_data_error_maps_to_409():
    from sqlalchemy.orm.exc import StaleDataError

    app = create_app()

    @app.get("/boom")
    def boom():
        raise StaleDataError("UPDATE statement on table 'referrals' expected to update 1 row")

    resp = TestClient(app).get("/boom")
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "conflict"


def test_validation_errors_use_error_envelope():
    resp = TestClient(create_app()).post("/api/v1/auth/login", json={"email": "not-an-email"})
    assert resp.status_code == 422
    body = resp.json()["error"]
    assert body["code"] == "validation_failed"
    locs = [e["loc"][-1] for e in body["details"]["errors"]]
    assert "email" in locs and "password" in locs


@pytest.mark.parametrize(
    "url",
    [
        "postgres://u:p@h:5432/db",
        "postgresql://u:p@h:5432/db",
        "postgresql+psycopg://u:p@h:5432/db",
    ],
)
def test_database_url_normalised_to_psycopg3(url):
    assert Settings(database_url=url).database_url == "postgresql+psycopg://u:p@h:5432/db"


def test_demo_env_requires_strong_secret_too():
    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings(env="demo")
    assert Settings(env="demo", jwt_secret="z" * 40).is_hardened
