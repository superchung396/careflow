"""Deterministic synthetic demo data.

Usage::

    python -m app.seed            # seed an empty database
    python -m app.seed --check    # exit 1 if the database has not been seeded

Every person, phone number and email address below is fictional. Phone
numbers use the 555-01xx range reserved for fiction; emails use the
``example.org`` / ``careflow.example`` reserved domains.

Rows are written directly (not through the API services) so that timestamps
can be spread realistically over the past weeks; the seed preserves every
invariant the services and database constraints enforce.
"""

import argparse
import random
import sys
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import session_factory
from app.domain.catalog import APPOINTMENT_LOCATIONS, SPECIALTIES
from app.domain.referral_workflow import Priority, ReferralStatus, sla_due_at
from app.models.appointment import Appointment, AppointmentStatus
from app.models.audit import AuditLog
from app.models.patient import Patient
from app.models.referral import Referral, ReferralEvent
from app.models.task import CareTask, TaskStatus
from app.models.user import Role, User
from app.security import hash_password

DEMO_PASSWORD = "CareFlow-Demo-2020!"  # noqa: S105 - documented demo credential
CLINIC_TZ = ZoneInfo("America/New_York")
SEED = 20261130

FIRST = [
    "Avery", "Blake", "Casey", "Devon", "Emerson", "Finley", "Gray", "Harper", "Indigo",
    "Jules", "Kai", "Logan", "Marlow", "Noel", "Oakley", "Parker", "Quinn", "Reese",
    "Sage", "Tatum", "Umi", "Vale", "Wren", "Yael", "Zion", "Rowan", "Ellis", "Sasha",
]  # fmt: skip
LAST = [
    "Ashdown", "Brightwater", "Calloway", "Dunmore", "Everly", "Fairbanks", "Glenhaven",
    "Hollis", "Ivers", "Juniper", "Kestrel", "Larkspur", "Merriweather", "Northcott",
    "Oakhurst", "Pemberton", "Quill", "Ravenscroft", "Stillwater", "Thornbury", "Underhill",
    "Vantage", "Whitlock", "Yarrow",
]  # fmt: skip
REASONS = {
    "Cardiology": ["Exertional chest discomfort", "Palpitations with dizziness", "New murmur"],
    "Dermatology": ["Changing pigmented lesion", "Refractory eczema", "Suspected psoriasis"],
    "Endocrinology": ["Poorly controlled type 2 diabetes", "Thyroid nodule", "Low sodium"],
    "Gastroenterology": ["Iron deficiency anaemia", "Chronic reflux", "Altered bowel habit"],
    "Neurology": ["Recurrent migraine", "First seizure", "Tremor evaluation"],
    "Orthopedics": ["Knee instability after fall", "Chronic shoulder pain", "Hip osteoarthritis"],
    "Pulmonology": ["Chronic cough", "Abnormal chest imaging", "Suspected sleep apnoea"],
    "Rheumatology": ["Inflammatory joint pain", "Raised inflammatory markers", "Gout flares"],
}
PRACTICES = [
    ("Dr. Morgan Lee", "Lakeside Family Practice"),
    ("Dr. Sam Ortiz", "Riverbend Medical Group"),
    ("Dr. Priya Natarajan", "Northgate Community Clinic"),
    ("Dr. Alex Chen", "Harbor View Primary Care"),
    ("Dr. Jamie Okafor", "Cedar Hill Health Center"),
]
SCHEDULE_DELAY_HOURS = {
    Priority.EMERGENT: (2, 30),
    Priority.URGENT: (8, 90),
    Priority.ROUTINE: (24, 380),
}


@dataclass
class SlotBook:
    """Tracks taken appointment slots per clinician to respect the exclusion constraint."""

    taken: dict = field(default_factory=dict)

    def next_free(self, clinician_id, earliest: datetime, rng: random.Random) -> datetime:
        day = earliest.astimezone(CLINIC_TZ).date()
        for _ in range(120):
            if day.weekday() < 5:
                slots = [time(h, m) for h in range(9, 17) for m in (0, 30)]
                rng.shuffle(slots)
                for t in slots:
                    start = datetime.combine(day, t, tzinfo=CLINIC_TZ).astimezone(UTC)
                    key = (clinician_id, start)
                    if start >= earliest and key not in self.taken:
                        self.taken[key] = True
                        return start
            day += timedelta(days=1)
        raise RuntimeError("no free slot found")


def _users(db: Session) -> tuple[User, list[User], dict[str, list[User]]]:
    pw = hash_password(DEMO_PASSWORD)
    admin = User(
        email="admin@careflow.example", full_name="Alex Admin", role=Role.ADMIN, hashed_password=pw
    )
    coordinators = [
        User(
            email="coordinator@careflow.example",
            full_name="Casey Coordinator",
            role=Role.COORDINATOR,
            hashed_password=pw,
        ),
        User(
            email="jordan.coordinator@careflow.example",
            full_name="Jordan Rivers",
            role=Role.COORDINATOR,
            hashed_password=pw,
        ),
    ]
    clinicians: dict[str, list[User]] = {}
    names = iter(
        [
            "Dr. Quinn Hart", "Dr. Robin Patel", "Dr. Skyler Moss", "Dr. Taylor Brooks",
            "Dr. Elliot Vance", "Dr. Frankie Osei", "Dr. Harley Kim", "Dr. Jesse Moreau",
            "Dr. Kendall Reyes", "Dr. Lane Novak",
        ]
    )  # fmt: skip
    for spec in SPECIALTIES:
        count = 2 if spec in ("Cardiology", "Orthopedics") else 1
        clinicians[spec] = []
        for i in range(count):
            name = next(names)
            email = (
                "clinician@careflow.example"
                if spec == "Cardiology" and i == 0
                else f"{name.split()[-1].lower()}@careflow.example"
            )
            clinicians[spec].append(
                User(
                    email=email,
                    full_name=name,
                    role=Role.CLINICIAN,
                    specialty=spec,
                    hashed_password=pw,
                )
            )
    db.add_all([admin, *coordinators, *[c for cs in clinicians.values() for c in cs]])
    db.flush()
    return admin, coordinators, clinicians


def _patients(db: Session, rng: random.Random, n: int) -> list[Patient]:
    patients, seen = [], set()
    while len(patients) < n:
        first, last = rng.choice(FIRST), rng.choice(LAST)
        if (first, last) in seen:
            continue
        seen.add((first, last))
        dob = date(1940, 1, 1) + timedelta(days=rng.randint(0, 365 * 65))
        patients.append(
            Patient(
                first_name=first,
                last_name=last,
                date_of_birth=dob,
                sex=rng.choice(["female", "male", "female", "male", "other", "unknown"]),
                phone=f"+1 {rng.choice([202, 312, 617, 704])}-555-01{rng.randint(0, 99):02d}",
                email=f"{first.lower()}.{last.lower()}@example.org" if rng.random() < 0.7 else None,
                preferred_language=rng.choice(["en"] * 8 + ["es", "fr"]),
            )
        )
    db.add_all(patients)
    db.flush()
    return patients


def _event(r: Referral, kind: str, at: datetime, actor: User | None, **kw) -> ReferralEvent:
    return ReferralEvent(
        referral_id=r.id, kind=kind, actor_id=actor.id if actor else None, created_at=at, **kw
    )


def seed(db: Session, *, now: datetime | None = None, referrals: int = 140) -> dict[str, int]:
    now = now or datetime.now(UTC)
    rng = random.Random(SEED)
    admin, coordinators, clinicians = _users(db)
    patients = _patients(db, rng, 70)
    slots = SlotBook()
    counts = {s.value: 0 for s in ReferralStatus}
    counts["scheduled"] += _demo_today(
        db, rng, now, patients, coordinators[0], clinicians["Cardiology"][0], slots
    )

    for _ in range(referrals):
        spec = rng.choice(SPECIALTIES)
        priority = rng.choices(list(Priority), weights=[6, 3, 1])[0]
        received = now - timedelta(hours=rng.uniform(0.5, 24 * 26))
        coordinator = rng.choice(coordinators)
        provider, org = rng.choice(PRACTICES)
        r = Referral(
            patient_id=rng.choice(patients).id,
            specialty=spec,
            priority=priority,
            status=ReferralStatus.RECEIVED,
            reason=f"{rng.choice(REASONS[spec])} (synthetic case).",
            referring_provider_name=provider,
            referring_provider_email=f"referrals@{org.split()[0].lower()}.example.org",
            referring_organization=org,
            created_by_id=coordinator.id,
            received_at=received,
            sla_due_at=sla_due_at(received, priority),
            created_at=received,
            updated_at=received,
        )
        db.add(r)
        db.flush()
        events = [_event(r, "created", received, coordinator, to_status="received")]

        roll = rng.random()
        triage_at = received + timedelta(hours=rng.uniform(0.5, 30))
        if rng.random() < 0.08:
            triage_at = now + timedelta(days=1)  # still waiting in the intake queue
        if roll < 0.05 and triage_at < now:
            r.status = ReferralStatus.DECLINED
            r.closed_at = triage_at
            r.closed_reason = rng.choice(
                ["Does not meet referral criteria", "Duplicate referral", "Out of network"]
            )
            events.append(_event(r, "decline", triage_at, coordinator, from_status="received",
                                 to_status="declined", note=r.closed_reason))  # fmt: skip
        elif triage_at < now:
            clinician = rng.choice(clinicians[spec])
            r.status = ReferralStatus.TRIAGED
            r.triaged_at = triage_at
            r.assigned_clinician_id = clinician.id
            events.append(_event(r, "triage", triage_at, coordinator, from_status="received",
                                 to_status="triaged"))  # fmt: skip
            lo, hi = SCHEDULE_DELAY_HOURS[priority]
            scheduled_at = received + timedelta(hours=rng.uniform(lo, hi))
            # Booking always happens after triage.
            scheduled_at = max(scheduled_at, triage_at + timedelta(hours=rng.uniform(0.5, 4)))
            schedule_task = CareTask(
                referral_id=r.id,
                title=f"Schedule appointment for {r.reference}",
                assignee_id=coordinator.id,
                due_at=r.sla_due_at,
                status=TaskStatus.OPEN,
                created_by_id=coordinator.id,
                created_at=triage_at,
            )
            db.add(schedule_task)
            if scheduled_at < now:
                lead = {Priority.EMERGENT: 1, Priority.URGENT: 3, Priority.ROUTINE: 10}[priority]
                earliest = scheduled_at + timedelta(hours=rng.uniform(2, 24 * lead))
                start = slots.next_free(clinician.id, earliest, rng)
                appt = Appointment(
                    referral_id=r.id,
                    clinician_id=clinician.id,
                    starts_at=start,
                    ends_at=start + timedelta(minutes=30),
                    location=rng.choice(APPOINTMENT_LOCATIONS),
                    status=AppointmentStatus.BOOKED,
                    created_by_id=coordinator.id,
                    created_at=scheduled_at,
                )
                db.add(appt)
                r.status = ReferralStatus.SCHEDULED
                r.first_scheduled_at = scheduled_at
                schedule_task.status = TaskStatus.DONE
                schedule_task.completed_at = scheduled_at
                events.append(_event(r, "schedule", scheduled_at, coordinator,
                                     from_status="triaged", to_status="scheduled",
                                     note=f"{start.isoformat()} with {clinician.full_name}"))  # fmt: skip
                if start + timedelta(hours=2) < now:
                    outcome_at = start + timedelta(minutes=35)
                    if rng.random() < 0.12:
                        appt.status = AppointmentStatus.NO_SHOW
                        r.status = ReferralStatus.TRIAGED
                        events.append(_event(r, "unschedule", outcome_at, clinician,
                                             from_status="scheduled", to_status="triaged",
                                             note="Patient did not attend"))  # fmt: skip
                        db.add(
                            CareTask(
                                referral_id=r.id,
                                title=f"Schedule appointment for {r.reference} (missed visit)",
                                assignee_id=coordinator.id,
                                due_at=outcome_at + timedelta(days=2),
                                status=TaskStatus.OPEN,
                                created_by_id=clinician.id,
                                created_at=outcome_at,
                            )
                        )
                    else:
                        appt.status = AppointmentStatus.ATTENDED
                        events.append(_event(r, "attended", outcome_at, clinician))
                        if rng.random() < 0.9:
                            done_at = outcome_at + timedelta(hours=rng.uniform(1, 30))
                            done_at = min(done_at, now - timedelta(minutes=5))
                            r.status = ReferralStatus.COMPLETED
                            r.completed_at = done_at
                            events.append(_event(r, "complete", done_at, clinician,
                                                 from_status="scheduled", to_status="completed"))  # fmt: skip
            elif rng.random() < 0.1:
                cancel_at = min(triage_at + timedelta(hours=6), now)
                r.status = ReferralStatus.CANCELLED
                r.closed_at = cancel_at
                r.closed_reason = "Patient chose another provider"
                schedule_task.status = TaskStatus.CANCELLED
                events.append(_event(r, "cancel", cancel_at, coordinator, from_status="triaged",
                                     to_status="cancelled", note=r.closed_reason))  # fmt: skip
        r.updated_at = max(e.created_at for e in events)
        db.add_all(events)
        counts[r.status.value] += 1

    db.add(
        AuditLog(
            actor_id=admin.id,
            action="seed.load",
            entity_type="system",
            details={"referrals": referrals, "seed": SEED},
        )
    )
    db.flush()
    return counts


def _demo_today(db, rng, now, patients, coordinator, clinician, slots) -> int:
    """Two booked appointments that started earlier today for the demo clinician,
    so the 'record outcome → complete' path can be shown immediately."""
    for hours_ago in (3, 1.5):
        received = now - timedelta(days=2, hours=hours_ago)
        start = (now - timedelta(hours=hours_ago)).replace(second=0, microsecond=0)
        start = start.replace(minute=(start.minute // 30) * 30)
        r = Referral(
            patient_id=rng.choice(patients).id,
            specialty="Cardiology",
            priority=Priority.URGENT,
            status=ReferralStatus.SCHEDULED,
            reason="Follow-up of abnormal stress test (synthetic case).",
            referring_provider_name=PRACTICES[0][0],
            referring_provider_email="referrals@lakeside.example.org",
            referring_organization=PRACTICES[0][1],
            created_by_id=coordinator.id,
            assigned_clinician_id=clinician.id,
            received_at=received,
            sla_due_at=sla_due_at(received, Priority.URGENT),
            triaged_at=received + timedelta(hours=2),
            first_scheduled_at=received + timedelta(hours=5),
            created_at=received,
        )
        db.add(r)
        db.flush()
        slots.taken[(clinician.id, start)] = True
        db.add(
            Appointment(
                referral_id=r.id,
                clinician_id=clinician.id,
                starts_at=start,
                ends_at=start + timedelta(minutes=30),
                location="Main Campus — Clinic A",
                status=AppointmentStatus.BOOKED,
                created_by_id=coordinator.id,
            )
        )
        db.add_all(
            [
                _event(r, "created", received, coordinator, to_status="received"),
                _event(r, "triage", received + timedelta(hours=2), coordinator,
                       from_status="received", to_status="triaged"),
                _event(r, "schedule", received + timedelta(hours=5), coordinator,
                       from_status="triaged", to_status="scheduled"),
            ]
        )  # fmt: skip
    return 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="only report whether data exists")
    parser.add_argument("--referrals", type=int, default=140)
    args = parser.parse_args(argv)

    settings = get_settings()
    with session_factory()() as db:
        existing = db.scalar(select(func.count()).select_from(User)) or 0
        if args.check:
            print(f"users={existing}")
            return 0 if existing else 1
        if settings.env == "production":
            print("Refusing to load synthetic demo data with CAREFLOW_ENV=production")
            return 2
        if existing:
            print(f"Database already has {existing} users; skipping seed.")
            return 0
        counts = seed(db, referrals=args.referrals)
        db.commit()
    print("Seeded synthetic demo data:", ", ".join(f"{k}={v}" for k, v in counts.items()))
    print(f"Demo password for all accounts: {DEMO_PASSWORD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
