import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    DateTime,
    Enum,
    FetchedValue,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, raiseload, relationship

from app.db import Base
from app.domain.referral_workflow import Priority, ReferralStatus
from app.models.base import Timestamps, UUIDPrimaryKey, utcnow
from app.models.patient import Patient
from app.models.user import User

if TYPE_CHECKING:
    from app.models.appointment import Appointment
    from app.models.task import CareTask


def _enum(cls: type, name: str) -> Enum:
    return Enum(cls, name=name, values_callable=lambda e: [m.value for m in e])


class Referral(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "referrals"
    __table_args__ = (
        Index("ix_referrals_status_sla", "status", "sla_due_at"),
        Index("ix_referrals_patient", "patient_id"),
        Index("ix_referrals_clinician", "assigned_clinician_id"),
        Index("ix_referrals_received_at", "received_at"),
    )

    reference: Mapped[str] = mapped_column(
        String(20), unique=True, nullable=False, server_default=FetchedValue()
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False
    )
    specialty: Mapped[str] = mapped_column(String(80), nullable=False)
    priority: Mapped[Priority] = mapped_column(_enum(Priority, "referral_priority"), nullable=False)
    status: Mapped[ReferralStatus] = mapped_column(
        _enum(ReferralStatus, "referral_status"), nullable=False, default=ReferralStatus.RECEIVED
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    triage_notes: Mapped[str | None] = mapped_column(Text)

    referring_provider_name: Mapped[str] = mapped_column(String(120), nullable=False)
    referring_provider_email: Mapped[str | None] = mapped_column(String(254))
    referring_organization: Mapped[str | None] = mapped_column(String(160))

    assigned_clinician_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sla_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    triaged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_reason: Mapped[str | None] = mapped_column(Text)

    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    patient: Mapped[Patient] = relationship(lazy="joined")
    assigned_clinician: Mapped[User | None] = relationship(
        foreign_keys=[assigned_clinician_id], lazy="joined"
    )
    events: Mapped[list["ReferralEvent"]] = relationship(
        back_populates="referral", order_by="ReferralEvent.id", lazy="selectin"
    )

    appointments: Mapped[list["Appointment"]] = relationship(
        order_by="Appointment.starts_at", lazy="selectin", viewonly=True
    )
    tasks: Mapped[list["CareTask"]] = relationship(
        order_by="CareTask.created_at", lazy="selectin", viewonly=True
    )

    # Collections only needed on the detail view; list queries opt out with
    # ``list_load_options()`` to avoid three extra SELECT ... IN queries per page.

    # SQLAlchemy increments ``version`` on every UPDATE and adds
    # "WHERE version = :old" so concurrent writers get StaleDataError.
    __mapper_args__ = {"version_id_col": version}


def list_load_options() -> tuple:
    """Loader options for list/worklist queries: never load the detail collections."""
    return (
        raiseload(Referral.events),
        raiseload(Referral.appointments),
        raiseload(Referral.tasks),
    )


class ReferralEvent(Base):
    """Timeline entry for a referral (status changes, notes, bookings)."""

    __tablename__ = "referral_events"
    __table_args__ = (Index("ix_referral_events_referral", "referral_id", "id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    referral_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("referrals.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str | None] = mapped_column(String(20))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), default=utcnow
    )

    referral: Mapped[Referral] = relationship(back_populates="events")
    actor: Mapped[User | None] = relationship(lazy="joined")
