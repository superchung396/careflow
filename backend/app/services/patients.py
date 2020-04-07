import uuid

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.errors import ConflictError, NotFoundError, ValidationFailedError
from app.models.patient import Patient
from app.models.user import User
from app.schemas.patient import PatientCreate, PatientUpdate
from app.services import audit
from app.services.pagination import escape_like

# Must match the expression of ix_patients_search_trgm (migration 0001) so the
# planner can use the trigram index.
SEARCH_EXPR = func.lower(Patient.last_name + " " + Patient.first_name + " " + Patient.mrn)

REQUIRED_FIELDS = {"first_name", "last_name", "date_of_birth", "sex", "preferred_language"}


def search_stmt(q: str | None) -> Select[tuple[Patient]]:
    stmt = select(Patient)
    if q:
        terms = [t for t in q.lower().split() if t]
        for term in terms:
            stmt = stmt.where(SEARCH_EXPR.like(f"%{escape_like(term)}%", escape="\\"))
    return stmt.order_by(Patient.last_name, Patient.first_name, Patient.id)


def get_patient(db: Session, patient_id: uuid.UUID) -> Patient:
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise NotFoundError("Patient not found")
    return patient


def find_duplicate(db: Session, data: PatientCreate) -> Patient | None:
    return db.scalar(
        select(Patient).where(
            func.lower(Patient.first_name) == data.first_name.lower(),
            func.lower(Patient.last_name) == data.last_name.lower(),
            Patient.date_of_birth == data.date_of_birth,
        )
    )


def create_patient(db: Session, data: PatientCreate, actor: User) -> Patient:
    existing = find_duplicate(db, data)
    if existing is not None:
        raise ConflictError(
            "A patient with the same name and date of birth already exists",
            details={"existing_patient_id": str(existing.id), "mrn": existing.mrn},
        )
    patient = Patient(**data.model_dump())
    db.add(patient)
    db.flush()
    audit.record(
        db, actor_id=actor.id, action="patient.create", entity_type="patient", entity_id=patient.id
    )
    return patient


def update_patient(db: Session, patient: Patient, data: PatientUpdate, actor: User) -> Patient:
    changes = data.model_dump(exclude_unset=True)
    nulled = sorted(f for f in REQUIRED_FIELDS if f in changes and changes[f] is None)
    if nulled:
        raise ValidationFailedError("Required fields cannot be cleared", details={"fields": nulled})
    for field, value in changes.items():
        setattr(patient, field, value)
    db.flush()
    # Record which fields changed, never their values (avoid copying PHI into the log).
    audit.record(
        db,
        actor_id=actor.id,
        action="patient.update",
        entity_type="patient",
        entity_id=patient.id,
        details={"fields": sorted(changes)},
    )
    return patient
