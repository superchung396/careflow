"""referrals and referral timeline events

Revision ID: 0002
Revises: 0001
Create Date: 2020-05-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STATUSES = ("received", "triaged", "scheduled", "completed", "declined", "cancelled")
PRIORITIES = ("routine", "urgent", "emergent")


def upgrade() -> None:
    bind = op.get_bind()
    postgresql.ENUM(*STATUSES, name="referral_status").create(bind, checkfirst=True)
    postgresql.ENUM(*PRIORITIES, name="referral_priority").create(bind, checkfirst=True)
    op.execute("CREATE SEQUENCE referral_reference_seq START WITH 1000")

    uuid_fk = postgresql.UUID(as_uuid=True)
    op.create_table(
        "referrals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "reference",
            sa.String(20),
            nullable=False,
            unique=True,
            server_default=sa.text("'REF-' || nextval('referral_reference_seq')"),
        ),
        sa.Column(
            "patient_id", uuid_fk, sa.ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("specialty", sa.String(80), nullable=False),
        sa.Column(
            "priority", postgresql.ENUM(name="referral_priority", create_type=False), nullable=False
        ),
        sa.Column(
            "status",
            postgresql.ENUM(name="referral_status", create_type=False),
            nullable=False,
            server_default="received",
        ),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("triage_notes", sa.Text),
        sa.Column("referring_provider_name", sa.String(120), nullable=False),
        sa.Column("referring_provider_email", sa.String(254)),
        sa.Column("referring_organization", sa.String(160)),
        sa.Column("assigned_clinician_id", uuid_fk, sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column(
            "created_by_id", uuid_fk, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sla_due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("triaged_at", sa.DateTime(timezone=True)),
        sa.Column("first_scheduled_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.Column("closed_reason", sa.Text),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        # Integrity rules that must hold regardless of which code path wrote the row.
        sa.CheckConstraint("sla_due_at > received_at", name="ck_referrals_sla_after_receipt"),
        sa.CheckConstraint(
            "status <> 'completed' OR completed_at IS NOT NULL",
            name="ck_referrals_completed_has_timestamp",
        ),
        sa.CheckConstraint(
            "status NOT IN ('declined', 'cancelled') OR "
            "(closed_at IS NOT NULL AND closed_reason IS NOT NULL)",
            name="ck_referrals_closed_has_reason",
        ),
        sa.CheckConstraint(
            "status NOT IN ('scheduled', 'completed') OR first_scheduled_at IS NOT NULL",
            name="ck_referrals_scheduled_has_timestamp",
        ),
        sa.CheckConstraint("length(btrim(reason)) > 0", name="ck_referrals_reason_not_blank"),
    )
    op.create_index("ix_referrals_status_sla", "referrals", ["status", "sla_due_at"])
    op.create_index("ix_referrals_patient", "referrals", ["patient_id"])
    op.create_index("ix_referrals_clinician", "referrals", ["assigned_clinician_id"])
    op.create_index("ix_referrals_received_at", "referrals", ["received_at"])

    op.create_table(
        "referral_events",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column(
            "referral_id",
            uuid_fk,
            sa.ForeignKey("referrals.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("from_status", sa.String(20)),
        sa.Column("to_status", sa.String(20)),
        sa.Column("actor_id", uuid_fk, sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("note", sa.Text),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_referral_events_referral", "referral_events", ["referral_id", "id"])


def downgrade() -> None:
    op.drop_table("referral_events")
    op.drop_table("referrals")
    op.execute("DROP SEQUENCE IF EXISTS referral_reference_seq")
    bind = op.get_bind()
    postgresql.ENUM(name="referral_priority").drop(bind, checkfirst=True)
    postgresql.ENUM(name="referral_status").drop(bind, checkfirst=True)
