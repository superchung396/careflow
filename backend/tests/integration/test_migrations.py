"""The ORM models and the hand-written migrations must describe the same schema."""

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

import app.models  # noqa: F401
from app.db import Base

# Objects intentionally created only in migrations (expression / partial indexes
# that the ORM does not need to know about).
MIGRATION_ONLY_INDEXES = {"ix_patients_search_trgm", "uq_appointments_one_booked_per_referral",
                          "ix_audit_failed_logins"}  # fmt: skip


def _relevant(diff) -> bool:
    return not (diff[0] == "remove_index" and diff[1].name in MIGRATION_ONLY_INDEXES)


def test_models_match_migrations(engine):
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        diffs = [d for d in compare_metadata(ctx, Base.metadata) if _relevant(d)]
    assert diffs == [], diffs
