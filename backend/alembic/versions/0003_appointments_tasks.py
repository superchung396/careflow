"""appointments (with no-overlap exclusion constraint) and care tasks

Revision ID: 0003
Revises: 0002
Create Date: 2020-06-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # btree_gist lets a GiST exclusion constraint combine "=" on a UUID with
    # "&&" (overlaps) on a time range.
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    bind = op.get_bind()
    postgresql.ENUM("booked", "attended", "no_show", "cancelled", name="appointment_status").create(
        bind, checkfirst=True
    )
    postgresql.ENUM("open", "done", "cancelled", name="task_status").create(bind, checkfirst=True)
    uuid_t = postgresql.UUID(as_uuid=True)

    op.create_table(
        "appointments",
        sa.Column("id", uuid_t, primary_key=True),
        sa.Column(
            "referral_id", uuid_t, sa.ForeignKey("referrals.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "clinician_id", uuid_t, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("location", sa.String(120), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(name="appointment_status", create_type=False),
            nullable=False,
            server_default="booked",
        ),
        sa.Column("outcome_note", sa.Text),
        sa.Column(
            "created_by_id", uuid_t, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("ends_at > starts_at", name="ck_appointments_positive_duration"),
        sa.CheckConstraint(
            "ends_at - starts_at <= interval '4 hours'", name="ck_appointments_max_duration"
        ),
    )
    op.create_index("ix_appointments_referral", "appointments", ["referral_id"])
    op.create_index("ix_appointments_clinician_start", "appointments", ["clinician_id", "starts_at"])

    # A clinician cannot hold two booked appointments whose [start, end) ranges overlap.
    # Enforced by the database so concurrent bookings cannot race past an app-level check.
    op.execute(
        """
        ALTER TABLE appointments ADD CONSTRAINT ex_appointments_no_overlap
        EXCLUDE USING gist (
            clinician_id WITH =,
            tstzrange(starts_at, ends_at, '[)') WITH &&
        ) WHERE (status = 'booked')
        """
    )
    # At most one live booking per referral.
    op.execute(
        "CREATE UNIQUE INDEX uq_appointments_one_booked_per_referral "
        "ON appointments (referral_id) WHERE status = 'booked'"
    )

    op.create_table(
        "care_tasks",
        sa.Column("id", uuid_t, primary_key=True),
        sa.Column(
            "referral_id", uuid_t, sa.ForeignKey("referrals.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("assignee_id", uuid_t, sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column(
            "status",
            postgresql.ENUM(name="task_status", create_type=False),
            nullable=False,
            server_default="open",
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_by_id", uuid_t, sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "(status = 'done') = (completed_at IS NOT NULL)", name="ck_care_tasks_completed_at"
        ),
    )
    op.create_index("ix_care_tasks_referral", "care_tasks", ["referral_id"])
    op.create_index("ix_care_tasks_assignee_open", "care_tasks", ["assignee_id", "due_at"])


def downgrade() -> None:
    op.drop_table("care_tasks")
    op.drop_table("appointments")
    bind = op.get_bind()
    postgresql.ENUM(name="task_status").drop(bind, checkfirst=True)
    postgresql.ENUM(name="appointment_status").drop(bind, checkfirst=True)
