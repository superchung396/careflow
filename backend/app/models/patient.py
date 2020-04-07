from datetime import date

from sqlalchemy import Date, FetchedValue, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.base import Timestamps, UUIDPrimaryKey


class Patient(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "patients"
    # A trigram GIN index over lower(last_name, first_name, mrn) is created in
    # migration 0001 to support fast "contains" search (see services/patients.py).

    mrn: Mapped[str] = mapped_column(
        String(20), unique=True, nullable=False, server_default=FetchedValue()
    )
    first_name: Mapped[str] = mapped_column(String(80), nullable=False)
    last_name: Mapped[str] = mapped_column(String(80), nullable=False)
    date_of_birth: Mapped[date] = mapped_column(Date, nullable=False)
    sex: Mapped[str] = mapped_column(String(10), nullable=False)  # FHIR administrative gender
    phone: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(254))
    preferred_language: Mapped[str] = mapped_column(String(35), nullable=False, default="en")

    @property
    def display_name(self) -> str:
        return f"{self.last_name}, {self.first_name}"
