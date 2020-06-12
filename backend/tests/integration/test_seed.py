from datetime import UTC, datetime

from sqlalchemy import func, select

from app.models.appointment import Appointment, AppointmentStatus
from app.models.referral import Referral
from app.models.user import User
from app.seed import DEMO_PASSWORD, seed


def test_seed_produces_consistent_demo_data(db, client):
    counts = seed(db, now=datetime.now(UTC), referrals=60)
    db.flush()
    assert sum(counts.values()) == 62  # 60 random + 2 demo-day appointments
    assert db.scalar(select(func.count()).select_from(Referral)) == 62
    assert counts["completed"] > 0 and counts["triaged"] > 0

    # Every scheduled referral has one live booking, or an attended visit
    # awaiting the clinician's completion.
    scheduled = db.scalars(select(Referral).where(Referral.status == "scheduled")).all()
    live = {AppointmentStatus.BOOKED, AppointmentStatus.ATTENDED}
    for r in scheduled:
        assert len([a for a in r.appointments if a.status in live]) == 1, r.reference

    # Demo accounts can log in, and the demo clinician has a past booked visit today.
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "clinician@careflow.example", "password": DEMO_PASSWORD},
    )
    assert resp.status_code == 200
    clinician = db.scalar(select(User).where(User.email == "clinician@careflow.example"))
    due_now = db.scalars(
        select(Appointment).where(
            Appointment.clinician_id == clinician.id,
            Appointment.status == AppointmentStatus.BOOKED,
            Appointment.starts_at <= datetime.now(UTC),
        )
    ).all()
    assert len(due_now) >= 2

    dash = client.get(
        "/api/v1/dashboard", headers={"Authorization": f"Bearer {resp.json()['access_token']}"}
    )
    assert dash.status_code == 200
    assert dash.json()["sla"]["scheduled_last_30d"] > 0
