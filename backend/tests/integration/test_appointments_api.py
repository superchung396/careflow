from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.appointment import Appointment, AppointmentStatus
from app.models.user import Role


def _future(hours: float = 24) -> datetime:
    base = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    return base + timedelta(hours=hours)


@pytest.fixture
def triaged(client, coordinator, clinician, auth_headers, create_referral):
    def _make(**overrides):
        ref = create_referral(**overrides)
        resp = client.post(
            f"/api/v1/referrals/{ref['id']}/transitions",
            json={"action": "triage", "assigned_clinician_id": str(clinician.id)},
            headers=auth_headers(coordinator),
        )
        assert resp.status_code == 200, resp.text
        return resp.json()

    return _make


def _book(client, headers, ref_id, clinician_id, starts_at, minutes=30, **extra):
    return client.post(
        f"/api/v1/referrals/{ref_id}/appointments",
        json={
            "clinician_id": str(clinician_id),
            "starts_at": starts_at.isoformat(),
            "duration_minutes": minutes,
            **extra,
        },
        headers=headers,
    )


def test_triage_creates_schedule_task_and_booking_closes_it(
    client, coordinator, clinician, auth_headers, triaged
):
    ref = triaged()
    assert len(ref["tasks"]) == 1
    task = ref["tasks"][0]
    assert task["title"].startswith("Schedule appointment")
    assert task["assignee"]["id"] == str(coordinator.id)
    assert task["due_at"] == ref["sla"]["due_at"]

    resp = _book(client, auth_headers(coordinator), ref["id"], clinician.id, _future())
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "scheduled"
    assert body["sla"]["state"] == "met"
    assert body["first_scheduled_at"] is not None
    assert [a["status"] for a in body["appointments"]] == ["booked"]
    assert body["tasks"][0]["status"] == "done"


def test_cannot_book_untriaged_referral(
    client, coordinator, clinician, auth_headers, create_referral
):
    ref = create_referral()
    resp = _book(client, auth_headers(coordinator), ref["id"], clinician.id, _future())
    assert resp.status_code == 409


def test_overlapping_booking_is_rejected(client, coordinator, clinician, auth_headers, triaged):
    h = auth_headers(coordinator)
    start = _future(48)
    a, b = triaged(), triaged()
    assert _book(client, h, a["id"], clinician.id, start, 60).status_code == 201
    clash = _book(client, h, b["id"], clinician.id, start + timedelta(minutes=30))
    assert clash.status_code == 409
    assert "conflicting_appointment_id" in clash.json()["error"]["details"]
    # Back-to-back is fine: ranges are half-open [start, end).
    ok = _book(client, h, b["id"], clinician.id, start + timedelta(minutes=60))
    assert ok.status_code == 201, ok.text


def test_exclusion_constraint_blocks_overlap_even_without_app_check(
    db, coordinator, clinician, make_patient
):
    """Simulate a race: insert directly, bypassing the service-level pre-check."""
    from app.domain.referral_workflow import Priority
    from app.models.referral import Referral

    def _ref():
        now = datetime.now(UTC)
        r = Referral(
            patient_id=make_patient().id,
            specialty="Cardiology",
            priority=Priority.ROUTINE,
            reason="race test",
            referring_provider_name="Dr. X",
            created_by_id=coordinator.id,
            received_at=now,
            sla_due_at=now + timedelta(days=14),
        )
        db.add(r)
        db.flush()
        return r

    start = _future(72)
    db.add(
        Appointment(
            referral_id=_ref().id,
            clinician_id=clinician.id,
            starts_at=start,
            ends_at=start + timedelta(minutes=30),
            location="Telehealth",
            created_by_id=coordinator.id,
        )
    )
    db.flush()
    second = Appointment(
        referral_id=_ref().id,
        clinician_id=clinician.id,
        starts_at=start + timedelta(minutes=15),
        ends_at=start + timedelta(minutes=45),
        location="Telehealth",
        created_by_id=coordinator.id,
    )
    nested = db.begin_nested()
    db.add(second)
    with pytest.raises(IntegrityError, match="ex_appointments_no_overlap"):
        db.flush()
    nested.rollback()


def test_cancelled_slot_can_be_rebooked(client, coordinator, clinician, auth_headers, triaged):
    h = auth_headers(coordinator)
    start = _future(30)
    a = _book(client, h, triaged()["id"], clinician.id, start).json()
    appt_id = a["appointments"][0]["id"]
    cancel = client.post(
        f"/api/v1/appointments/{appt_id}/cancel", json={"reason": "Patient request"}, headers=h
    )
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "cancelled"
    detail = client.get(f"/api/v1/referrals/{a['id']}", headers=h).json()
    assert detail["status"] == "triaged"
    assert detail["sla"]["state"] == "met"  # first scheduling still counts
    assert _book(client, h, triaged()["id"], clinician.id, start).status_code == 201


def test_clinician_specialty_must_match(client, coordinator, make_user, auth_headers, triaged):
    derm = make_user(Role.CLINICIAN, specialty="Dermatology")
    resp = _book(client, auth_headers(coordinator), triaged()["id"], derm.id, _future())
    assert resp.status_code == 422


def test_booking_window_limits(client, coordinator, clinician, auth_headers, triaged):
    h = auth_headers(coordinator)
    ref = triaged()
    assert _book(client, h, ref["id"], clinician.id, _future(-24)).status_code == 422
    assert _book(client, h, ref["id"], clinician.id, _future(24 * 200)).status_code == 422
    naive = {"clinician_id": str(clinician.id), "starts_at": "2030-01-01T10:00:00"}
    resp = client.post(f"/api/v1/referrals/{ref['id']}/appointments", json=naive, headers=h)
    assert resp.status_code == 422


def test_full_happy_path_to_completion(client, coordinator, clinician, auth_headers, triaged):
    hc, hd = auth_headers(coordinator), auth_headers(clinician)
    ref = triaged()
    # Same-day walk-in documented 15 minutes after it started.
    booked = _book(client, hc, ref["id"], clinician.id, datetime.now(UTC) - timedelta(minutes=15))
    assert booked.status_code == 201, booked.text
    appt_id = booked.json()["appointments"][0]["id"]

    premature = client.post(
        f"/api/v1/referrals/{ref['id']}/transitions", json={"action": "complete"}, headers=hd
    )
    assert premature.status_code == 409

    outcome = client.post(
        f"/api/v1/appointments/{appt_id}/outcome",
        json={"outcome": "attended", "note": "Echo ordered"},
        headers=hd,
    )
    assert outcome.status_code == 200, outcome.text
    assert outcome.json()["status"] == "attended"

    done = client.post(
        f"/api/v1/referrals/{ref['id']}/transitions",
        json={"action": "complete", "note": "Plan sent to referrer"},
        headers=hd,
    )
    assert done.status_code == 200, done.text
    body = done.json()
    assert body["status"] == "completed"
    assert body["completed_at"] is not None
    kinds = [e["kind"] for e in body["events"]]
    assert kinds == ["created", "triage", "schedule", "attended", "complete"]


def test_outcome_rules(client, coordinator, clinician, make_user, auth_headers, triaged):
    hc = auth_headers(coordinator)
    future = _book(client, hc, triaged()["id"], clinician.id, _future(5)).json()
    appt_id = future["appointments"][0]["id"]
    # Coordinators cannot record clinical outcomes.
    assert (
        client.post(
            f"/api/v1/appointments/{appt_id}/outcome", json={"outcome": "attended"}, headers=hc
        ).status_code
        == 403
    )
    # Not before it starts.
    assert (
        client.post(
            f"/api/v1/appointments/{appt_id}/outcome",
            json={"outcome": "attended"},
            headers=auth_headers(clinician),
        ).status_code
        == 422
    )
    # Another clinician cannot record it.
    other = make_user(Role.CLINICIAN, specialty="Cardiology")
    assert (
        client.post(
            f"/api/v1/appointments/{appt_id}/outcome",
            json={"outcome": "attended"},
            headers=auth_headers(other),
        ).status_code
        == 403
    )


def test_no_show_returns_to_triaged_with_follow_up_task(
    client, coordinator, clinician, auth_headers, triaged
):
    hc = auth_headers(coordinator)
    ref = triaged()
    booked = _book(client, hc, ref["id"], clinician.id, datetime.now(UTC) - timedelta(minutes=5))
    appt_id = booked.json()["appointments"][0]["id"]
    resp = client.post(
        f"/api/v1/appointments/{appt_id}/outcome",
        json={"outcome": "no_show"},
        headers=auth_headers(clinician),
    )
    assert resp.status_code == 200
    detail = client.get(f"/api/v1/referrals/{ref['id']}", headers=hc).json()
    assert detail["status"] == "triaged"
    open_tasks = [t for t in detail["tasks"] if t["status"] == "open"]
    assert len(open_tasks) == 1
    assert "missed visit" in open_tasks[0]["title"]
    assert open_tasks[0]["assignee"]["id"] == str(coordinator.id)


def test_cancelling_scheduled_referral_cancels_appointment_and_tasks(
    client, coordinator, clinician, auth_headers, triaged, db
):
    hc = auth_headers(coordinator)
    ref = triaged()
    _book(client, hc, ref["id"], clinician.id, _future())
    client.post(
        f"/api/v1/referrals/{ref['id']}/tasks", json={"title": "Send intake forms"}, headers=hc
    )
    resp = client.post(
        f"/api/v1/referrals/{ref['id']}/transitions",
        json={"action": "cancel", "reason": "Patient moved away"},
        headers=hc,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "cancelled"
    assert [a["status"] for a in body["appointments"]] == ["cancelled"]
    assert {t["status"] for t in body["tasks"]} <= {"done", "cancelled"}
    assert db.query(Appointment).filter_by(status=AppointmentStatus.BOOKED).count() == 0


def test_calendar_lists_appointments_in_range(
    client, coordinator, clinician, auth_headers, triaged
):
    hc = auth_headers(coordinator)
    start = _future(26)
    _book(client, hc, triaged()["id"], clinician.id, start)
    resp = client.get(
        "/api/v1/appointments",
        params={
            "start": (start - timedelta(hours=1)).isoformat(),
            "end": (start + timedelta(hours=1)).isoformat(),
            "clinician_id": str(clinician.id),
        },
        headers=hc,
    )
    assert resp.status_code == 200, resp.text
    entries = resp.json()
    assert len(entries) == 1
    assert entries[0]["referral_reference"].startswith("REF-")
    mine = client.get(
        "/api/v1/appointments",
        params={
            "start": (start - timedelta(hours=1)).isoformat(),
            "end": (start + timedelta(hours=1)).isoformat(),
            "mine": True,
        },
        headers=auth_headers(clinician),
    ).json()
    assert len(mine) == 1
