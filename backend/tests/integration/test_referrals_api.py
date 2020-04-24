from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.models.audit import AuditLog
from app.models.user import Role


def _transition(client, headers, ref_id, **body):
    return client.post(f"/api/v1/referrals/{ref_id}/transitions", json=body, headers=headers)


def test_create_referral_computes_sla_and_timeline(create_referral):
    ref = create_referral(priority="emergent")
    assert ref["status"] == "received"
    assert ref["reference"].startswith("REF-")
    received = datetime.fromisoformat(ref["received_at"])
    due = datetime.fromisoformat(ref["sla"]["due_at"])
    assert due - received == timedelta(hours=24)
    assert ref["sla"]["state"] == "on_track"
    assert [e["kind"] for e in ref["events"]] == ["created"]
    assert set(ref["available_actions"]) == {"triage", "decline", "cancel"}


def test_create_rejects_unknown_specialty_and_patient(
    client, coordinator, auth_headers, make_patient
):
    h = auth_headers(coordinator)
    base = {
        "patient_id": str(make_patient().id),
        "specialty": "Astrology",
        "priority": "routine",
        "reason": "Not a real specialty",
        "referring_provider_name": "Dr. X",
    }
    assert client.post("/api/v1/referrals", json=base, headers=h).status_code == 422
    base |= {"specialty": "Neurology", "patient_id": "00000000-0000-0000-0000-000000000001"}
    assert client.post("/api/v1/referrals", json=base, headers=h).status_code == 422


def test_backdated_referral_can_already_be_breached(create_referral):
    received = (datetime.now(UTC) - timedelta(days=4)).isoformat()
    ref = create_referral(priority="urgent", received_at=received)
    assert ref["sla"]["state"] == "breached"
    assert ref["sla"]["remaining_seconds"] < 0


def test_received_at_limits(client, coordinator, auth_headers, make_patient):
    h = auth_headers(coordinator)
    body = {
        "patient_id": str(make_patient().id),
        "specialty": "Neurology",
        "priority": "routine",
        "reason": "Recurrent headaches",
        "referring_provider_name": "Dr. X",
    }
    future = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    old = (datetime.now(UTC) - timedelta(days=45)).isoformat()
    for received_at in (future, old, "2026-01-01T00:00:00"):
        resp = client.post(
            "/api/v1/referrals", json={**body, "received_at": received_at}, headers=h
        )
        assert resp.status_code == 422, received_at


def test_clinician_cannot_create_referral(client, clinician, auth_headers, make_patient):
    resp = client.post(
        "/api/v1/referrals",
        json={
            "patient_id": str(make_patient().id),
            "specialty": "Cardiology",
            "priority": "routine",
            "reason": "Palpitations",
            "referring_provider_name": "Dr. X",
        },
        headers=auth_headers(clinician),
    )
    assert resp.status_code == 403


def test_triage_upgrades_priority_and_assigns_clinician(
    client, coordinator, clinician, auth_headers, create_referral
):
    ref = create_referral(priority="routine")
    resp = _transition(
        client,
        auth_headers(coordinator),
        ref["id"],
        action="triage",
        priority="emergent",
        assigned_clinician_id=str(clinician.id),
        note="Escalated after reviewing ECG",
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "triaged"
    assert body["priority"] == "emergent"
    assert body["assigned_clinician"]["id"] == str(clinician.id)
    assert body["triage_notes"] == "Escalated after reviewing ECG"
    due = datetime.fromisoformat(body["sla"]["due_at"])
    assert due - datetime.fromisoformat(body["received_at"]) == timedelta(hours=24)
    kinds = [e["kind"] for e in body["events"]]
    assert kinds == ["created", "priority_changed", "triage"]
    assert body["version"] > ref["version"]


def test_triage_rejects_clinician_of_other_specialty(
    client, coordinator, make_user, auth_headers, create_referral
):
    derm = make_user(Role.CLINICIAN, specialty="Dermatology")
    ref = create_referral(specialty="Cardiology")
    resp = _transition(
        client,
        auth_headers(coordinator),
        ref["id"],
        action="triage",
        assigned_clinician_id=str(derm.id),
    )
    assert resp.status_code == 422
    assert "specialty" in resp.json()["error"]["message"]


def test_invalid_transition_is_409(client, coordinator, auth_headers, create_referral):
    ref = create_referral()
    h = auth_headers(coordinator)
    assert _transition(client, h, ref["id"], action="triage").status_code == 200
    again = _transition(client, h, ref["id"], action="triage")
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "invalid_transition"


def test_internal_actions_cannot_be_requested(client, admin, auth_headers, create_referral):
    ref = create_referral()
    resp = _transition(client, auth_headers(admin), ref["id"], action="schedule")
    assert resp.status_code == 422


def test_decline_requires_reason_and_closes(client, coordinator, auth_headers, create_referral):
    ref = create_referral()
    h = auth_headers(coordinator)
    assert _transition(client, h, ref["id"], action="decline").status_code == 422
    resp = _transition(client, h, ref["id"], action="decline", reason="Out of network")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "declined"
    assert body["closed_reason"] == "Out of network"
    assert body["sla"]["state"] == "not_applicable"
    assert body["available_actions"] == []


def test_role_cannot_perform_unpermitted_action(client, clinician, auth_headers, create_referral):
    ref = create_referral()
    resp = _transition(client, auth_headers(clinician), ref["id"], action="triage")
    assert resp.status_code == 403


def test_stale_version_is_rejected(client, coordinator, auth_headers, create_referral):
    ref = create_referral()
    h = auth_headers(coordinator)
    resp = _transition(client, h, ref["id"], action="triage", expected_version=ref["version"] + 5)
    assert resp.status_code == 409
    assert resp.json()["error"]["details"]["current_version"] == ref["version"]
    ok = _transition(client, h, ref["id"], action="triage", expected_version=ref["version"])
    assert ok.status_code == 200


def test_list_filters_and_sorting(client, coordinator, auth_headers, create_referral):
    h = auth_headers(coordinator)
    routine = create_referral(priority="routine", specialty="Neurology")
    emergent = create_referral(priority="emergent", specialty="Neurology")
    breached = create_referral(
        priority="urgent",
        specialty="Neurology",
        received_at=(datetime.now(UTC) - timedelta(days=5)).isoformat(),
    )

    resp = client.get("/api/v1/referrals", params={"specialty": "Neurology"}, headers=h).json()
    assert resp["total"] == 3
    # Default worklist order is by SLA due date: breached, then emergent, then routine.
    assert [r["id"] for r in resp["items"]] == [breached["id"], emergent["id"], routine["id"]]

    only_breached = client.get(
        "/api/v1/referrals", params={"specialty": "Neurology", "sla": "breached"}, headers=h
    ).json()
    assert [r["id"] for r in only_breached["items"]] == [breached["id"]]

    multi = client.get(
        "/api/v1/referrals",
        params=[("specialty", "Neurology"), ("priority", "routine"), ("priority", "emergent")],
        headers=h,
    ).json()
    assert multi["total"] == 2


def test_at_risk_filter_matches_domain_rule(client, coordinator, auth_headers, create_referral):
    h = auth_headers(coordinator)
    # Urgent: 72h window, at risk in the final 18h. Received 60h ago -> 12h left.
    at_risk = create_referral(
        priority="urgent",
        specialty="Pulmonology",
        received_at=(datetime.now(UTC) - timedelta(hours=60)).isoformat(),
    )
    create_referral(priority="urgent", specialty="Pulmonology")
    resp = client.get(
        "/api/v1/referrals", params={"specialty": "Pulmonology", "sla": "at_risk"}, headers=h
    ).json()
    assert [r["id"] for r in resp["items"]] == [at_risk["id"]]
    assert resp["items"][0]["sla"]["state"] == "at_risk"


def test_search_by_patient_name_and_reference(
    client, coordinator, auth_headers, create_referral, make_patient
):
    patient = make_patient(first_name="Morgan", last_name="Uniquename")
    ref = create_referral(patient_id=str(patient.id))
    h = auth_headers(coordinator)
    for q in ("uniquename", "Morgan Uniq", ref["reference"]):
        resp = client.get("/api/v1/referrals", params={"q": q}, headers=h).json()
        assert [r["id"] for r in resp["items"]] == [ref["id"]], q


def test_notes_and_view_audit(client, clinician, auth_headers, create_referral, db):
    ref = create_referral()
    h = auth_headers(clinician)
    note = client.post(
        f"/api/v1/referrals/{ref['id']}/notes", json={"note": "Called patient"}, headers=h
    )
    assert note.status_code == 201
    detail = client.get(f"/api/v1/referrals/{ref['id']}", headers=h).json()
    assert detail["events"][-1]["note"] == "Called patient"
    assert detail["events"][-1]["actor"]["id"] == str(clinician.id)
    views = db.scalars(
        select(AuditLog).where(AuditLog.action == "referral.view", AuditLog.entity_id == ref["id"])
    ).all()
    assert len(views) == 1


def test_reassign_and_unassign(client, coordinator, clinician, auth_headers, create_referral):
    ref = create_referral()
    h = auth_headers(coordinator)
    resp = client.post(
        f"/api/v1/referrals/{ref['id']}/assign",
        json={"assigned_clinician_id": str(clinician.id)},
        headers=h,
    )
    assert resp.status_code == 200
    assert resp.json()["assigned_clinician"]["id"] == str(clinician.id)
    resp = client.post(
        f"/api/v1/referrals/{ref['id']}/assign", json={"assigned_clinician_id": None}, headers=h
    )
    assert resp.json()["assigned_clinician"] is None


def test_mine_filter_for_clinician(client, coordinator, clinician, auth_headers, create_referral):
    ref = create_referral()
    create_referral()
    client.post(
        f"/api/v1/referrals/{ref['id']}/assign",
        json={"assigned_clinician_id": str(clinician.id)},
        headers=auth_headers(coordinator),
    )
    resp = client.get(
        "/api/v1/referrals", params={"mine": True}, headers=auth_headers(clinician)
    ).json()
    assert [r["id"] for r in resp["items"]] == [ref["id"]]
