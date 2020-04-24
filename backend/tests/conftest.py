"""Shared fixtures.

Integration tests run against a real PostgreSQL database named by
``TEST_DATABASE_URL``. The schema is rebuilt with Alembic once per session and
each test runs inside a transaction that is rolled back afterwards, so tests
are isolated without needing to TRUNCATE (which the audit trigger forbids).
"""

import os
import uuid
from collections.abc import Callable, Iterator
from datetime import date

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.main import create_app
from app.models.patient import Patient
from app.models.user import Role, User
from app.security import create_access_token, hash_password

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST_PASSWORD = "Sup3r-Secret-Pass!"
_TEST_HASH = hash_password(TEST_PASSWORD, rounds=4)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    for item in items:
        if "tests/integration" in item.nodeid.replace("\\", "/"):
            item.add_marker(pytest.mark.integration)


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set; skipping integration tests")
    eng = create_engine(url)
    with eng.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    cfg = Config(os.path.join(BACKEND_DIR, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND_DIR, "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    connection = engine.connect()
    outer = connection.begin()
    session = Session(
        bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
    )
    try:
        yield session
    finally:
        session.close()
        outer.rollback()
        connection.close()


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    app = create_app()

    def _override_db() -> Iterator[Session]:
        yield db

    app.dependency_overrides[get_db] = _override_db
    with TestClient(app) as c:
        yield c


@pytest.fixture
def make_user(db: Session) -> Callable[..., User]:
    def _make(
        role: Role = Role.COORDINATOR,
        *,
        email: str | None = None,
        specialty: str | None = None,
        full_name: str | None = None,
        is_active: bool = True,
    ) -> User:
        if role == Role.CLINICIAN and specialty is None:
            specialty = "Cardiology"
        user = User(
            email=email or f"{role.value}-{uuid.uuid4().hex[:8]}@careflow.example",
            full_name=full_name or f"Test {role.value.title()}",
            role=role,
            specialty=specialty,
            hashed_password=_TEST_HASH,
            is_active=is_active,
        )
        db.add(user)
        db.flush()
        return user

    return _make


@pytest.fixture
def auth_headers() -> Callable[[User], dict[str, str]]:
    def _headers(user: User) -> dict[str, str]:
        token, _ = create_access_token(user.id, user.role.value, get_settings())
        return {"Authorization": f"Bearer {token}"}

    return _headers


@pytest.fixture
def coordinator(make_user: Callable[..., User]) -> User:
    return make_user(Role.COORDINATOR, full_name="Casey Coordinator")


@pytest.fixture
def clinician(make_user: Callable[..., User]) -> User:
    return make_user(Role.CLINICIAN, full_name="Dr. Quinn Clinician", specialty="Cardiology")


@pytest.fixture
def admin(make_user: Callable[..., User]) -> User:
    return make_user(Role.ADMIN, full_name="Alex Admin")


@pytest.fixture
def make_patient(db: Session) -> Callable[..., Patient]:
    def _make(**overrides: object) -> Patient:
        values: dict[str, object] = {
            "first_name": "Jordan",
            "last_name": f"Testpatient{uuid.uuid4().hex[:6]}",
            "date_of_birth": date(1970, 5, 17),
            "sex": "unknown",
            "phone": "+1 555 010 1234",
        }
        values.update(overrides)
        patient = Patient(**values)
        db.add(patient)
        db.flush()
        return patient

    return _make


@pytest.fixture
def create_referral(client, make_patient, coordinator, auth_headers):
    """Create a referral through the API and return the response JSON."""

    def _create(**overrides: object) -> dict:
        patient_id = overrides.pop("patient_id", None) or str(make_patient().id)
        body = {
            "patient_id": patient_id,
            "specialty": "Cardiology",
            "priority": "urgent",
            "reason": "Exertional chest pain, abnormal ECG (synthetic case).",
            "referring_provider_name": "Dr. Riley Referrer",
            "referring_provider_email": "riley.referrer@example.org",
            "referring_organization": "Lakeside Family Practice",
            **overrides,
        }
        resp = client.post("/api/v1/referrals", json=body, headers=auth_headers(coordinator))
        assert resp.status_code == 201, resp.text
        return resp.json()

    return _create
