from sqlalchemy import select

from app.models.audit import AuditLog

PATIENT = {
    "first_name": "Avery",
    "last_name": "Synthetic",
    "date_of_birth": "1980-04-12",
    "sex": "female",
    "phone": "+1 555-010-2000",
    "email": "avery.synthetic@example.org",
}


def _create(client, headers, **overrides):
    return client.post("/api/v1/patients", json={**PATIENT, **overrides}, headers=headers)


def test_coordinator_registers_patient_with_generated_mrn(client, coordinator, auth_headers):
    resp = _create(client, auth_headers(coordinator))
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["mrn"].startswith("CF")
    assert body["last_name"] == "Synthetic"


def test_clinician_cannot_register_patient(client, clinician, auth_headers):
    assert _create(client, auth_headers(clinician)).status_code == 403


def test_duplicate_patient_is_conflict_with_existing_id(client, coordinator, auth_headers):
    h = auth_headers(coordinator)
    first = _create(client, h).json()
    dup = _create(client, h, first_name="AVERY")
    assert dup.status_code == 409
    assert dup.json()["error"]["details"]["existing_patient_id"] == first["id"]


def test_future_dob_and_bad_phone_rejected(client, coordinator, auth_headers):
    h = auth_headers(coordinator)
    assert _create(client, h, date_of_birth="2999-01-01").status_code == 422
    assert _create(client, h, phone="call me").status_code == 422


def test_search_by_name_fragment_and_mrn(client, coordinator, auth_headers):
    h = auth_headers(coordinator)
    a = _create(client, h).json()
    _create(client, h, first_name="Blake", last_name="Fictional", date_of_birth="1975-01-01")

    by_name = client.get("/api/v1/patients", params={"q": "synth"}, headers=h).json()
    assert [p["id"] for p in by_name["items"]] == [a["id"]]

    by_mrn = client.get("/api/v1/patients", params={"q": a["mrn"].lower()}, headers=h).json()
    assert by_mrn["total"] == 1

    multi = client.get("/api/v1/patients", params={"q": "avery synth"}, headers=h).json()
    assert multi["total"] == 1


def test_search_treats_wildcards_literally(client, coordinator, auth_headers):
    h = auth_headers(coordinator)
    _create(client, h)
    resp = client.get("/api/v1/patients", params={"q": "%"}, headers=h).json()
    assert resp["total"] == 0


def test_pagination(client, coordinator, auth_headers):
    h = auth_headers(coordinator)
    for i in range(5):
        _create(client, h, first_name=f"P{i}", last_name="Pager", date_of_birth="1990-01-01")
    page = client.get(
        "/api/v1/patients", params={"q": "pager", "page": 2, "page_size": 2}, headers=h
    ).json()
    assert page["total"] == 5
    assert len(page["items"]) == 2
    assert page["page"] == 2


def test_viewing_patient_is_audited(client, coordinator, clinician, auth_headers, db):
    created = _create(client, auth_headers(coordinator)).json()
    resp = client.get(f"/api/v1/patients/{created['id']}", headers=auth_headers(clinician))
    assert resp.status_code == 200
    views = db.scalars(
        select(AuditLog).where(
            AuditLog.action == "patient.view", AuditLog.entity_id == created["id"]
        )
    ).all()
    assert [v.actor_id for v in views] == [clinician.id]


def test_update_records_field_names_not_values(client, coordinator, auth_headers, db):
    h = auth_headers(coordinator)
    created = _create(client, h).json()
    resp = client.patch(
        f"/api/v1/patients/{created['id']}", json={"phone": "+1 555 010 9999"}, headers=h
    )
    assert resp.status_code == 200
    assert resp.json()["phone"] == "+1 555 010 9999"
    entry = db.scalar(select(AuditLog).where(AuditLog.action == "patient.update"))
    assert entry.details == {"fields": ["phone"]}
    assert "9999" not in str(entry.details)


def test_update_cannot_null_required_field(client, coordinator, auth_headers):
    h = auth_headers(coordinator)
    created = _create(client, h).json()
    resp = client.patch(f"/api/v1/patients/{created['id']}", json={"last_name": None}, headers=h)
    assert resp.status_code == 422


def test_unknown_patient_404(client, coordinator, auth_headers):
    resp = client.get(
        "/api/v1/patients/00000000-0000-0000-0000-000000000000",
        headers=auth_headers(coordinator),
    )
    assert resp.status_code == 404
