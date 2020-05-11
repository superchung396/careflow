from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models.notification import Channel, Notification, NotificationStatus
from app.notifications.adapters import SimulatedAdapter
from app.services import notifications as svc
from app.worker import process_one

SETTINGS = Settings(notification_max_attempts=2)


def _outbox(db, referral_id):
    return db.scalars(
        select(Notification)
        .where(Notification.referral_id == referral_id)
        .order_by(Notification.created_at, Notification.event)
    ).all()


def test_workflow_milestones_enqueue_notifications(
    client, coordinator, clinician, auth_headers, create_referral, db
):
    hc = auth_headers(coordinator)
    ref = create_referral()
    assert [(n.event, n.channel) for n in _outbox(db, ref["id"])] == [
        ("referral.received", Channel.EMAIL)
    ]
    client.post(f"/api/v1/referrals/{ref['id']}/transitions", json={"action": "triage"}, headers=hc)
    starts = (datetime.now(UTC) + timedelta(days=2)).replace(microsecond=0)
    client.post(
        f"/api/v1/referrals/{ref['id']}/appointments",
        json={"clinician_id": str(clinician.id), "starts_at": starts.isoformat()},
        headers=hc,
    )
    events = sorted(n.event for n in _outbox(db, ref["id"]))
    assert events == ["appointment.booked", "referral.received", "referral.scheduled"]
    sms = next(n for n in _outbox(db, ref["id"]) if n.channel == Channel.SMS)
    assert sms.recipient == "+1 555 010 1234"
    assert "Cardiology" not in sms.body


def test_no_email_enqueued_without_provider_email(create_referral, db):
    ref = create_referral(referring_provider_email=None)
    assert _outbox(db, ref["id"]) == []


def test_worker_delivers_and_dead_letters(db, create_referral, client, admin, auth_headers):
    ok = create_referral()
    bad = create_referral(referring_provider_email="fail.inbox@example.org")
    adapter = SimulatedAdapter()

    outcomes = []
    while (outcome := process_one(db, adapter, SETTINGS)) is not None:
        outcomes.append(outcome)
        # Make retries immediately due so the loop exercises dead-lettering.
        for n in db.scalars(select(Notification).where(Notification.status == "pending")):
            n.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
        db.flush()
    assert outcomes.count("sent") >= 1
    assert "failed" in outcomes and "dead" in outcomes

    good = _outbox(db, ok["id"])[0]
    assert good.status == NotificationStatus.SENT
    assert good.provider_message_id.startswith("sim-")
    dead = _outbox(db, bad["id"])[0]
    assert dead.status == NotificationStatus.DEAD
    assert dead.attempts == 2

    listing = client.get(
        "/api/v1/notifications", params={"status": "dead"}, headers=auth_headers(admin)
    ).json()
    assert str(dead.id) in [n["id"] for n in listing["items"]]

    retried = client.post(f"/api/v1/notifications/{dead.id}/retry", headers=auth_headers(admin))
    assert retried.status_code == 200
    assert retried.json()["status"] == "pending"
    again = client.post(f"/api/v1/notifications/{dead.id}/retry", headers=auth_headers(admin))
    assert again.status_code == 409


def test_clinician_cannot_view_outbox(client, clinician, auth_headers):
    assert client.get("/api/v1/notifications", headers=auth_headers(clinician)).status_code == 403


def test_skip_locked_prevents_double_claim(engine):
    """Two concurrent workers must never claim the same row."""
    with Session(engine) as setup:
        for i in range(2):
            setup.add(
                Notification(
                    event=f"test.skip_locked.{i}",
                    channel=Channel.EMAIL,
                    recipient="x@example.org",
                    body="b",
                    status=NotificationStatus.PENDING,
                    attempts=0,
                    next_attempt_at=datetime.now(UTC) - timedelta(minutes=1),
                )
            )
        setup.commit()
    try:
        with Session(engine) as a, Session(engine) as b, Session(engine) as c:
            now = datetime.now(UTC)
            first = svc.claim_next(a, now)
            second = svc.claim_next(b, now)
            assert first is not None and second is not None
            assert first.id != second.id
            # Both rows are locked by other transactions, so a third worker gets nothing.
            assert svc.claim_next(c, now) is None
            a.rollback()
            b.rollback()
            # Once released, the row is claimable again.
            assert svc.claim_next(c, now) is not None
            c.rollback()
    finally:
        with Session(engine) as cleanup:
            cleanup.execute(
                delete(Notification).where(Notification.event.like("test.skip_locked.%"))
            )
            cleanup.commit()
