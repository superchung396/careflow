def test_patient_fhir_resource(client, coordinator, auth_headers, make_patient):
    p = make_patient(
        first_name="Robin", last_name="Example", email="robin@example.org", sex="other"
    )
    resp = client.get(f"/api/v1/fhir/Patient/{p.id}", headers=auth_headers(coordinator))
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/fhir+json")
    r = resp.json()
    assert r["resourceType"] == "Patient"
    assert r["identifier"][0]["value"] == p.mrn
    assert r["name"][0] == {"use": "official", "family": "Example", "given": ["Robin"]}
    assert r["gender"] == "other"
    assert r["birthDate"] == "1970-05-17"
    assert {t["system"] for t in r["telecom"]} == {"phone", "email"}


def test_service_request_fhir_resource(
    client, coordinator, clinician, auth_headers, create_referral
):
    ref = create_referral(priority="emergent")
    client.post(
        f"/api/v1/referrals/{ref['id']}/transitions",
        json={"action": "triage", "assigned_clinician_id": str(clinician.id), "note": "Seen ECG"},
        headers=auth_headers(coordinator),
    )
    r = client.get(
        f"/api/v1/fhir/ServiceRequest/{ref['id']}", headers=auth_headers(coordinator)
    ).json()
    assert r["resourceType"] == "ServiceRequest"
    assert r["status"] == "active"
    assert r["intent"] == "order"
    assert r["priority"] == "stat"
    assert r["identifier"][0]["value"] == ref["reference"]
    assert r["subject"]["reference"] == f"Patient/{ref['patient']['id']}"
    assert r["performer"][0]["reference"] == f"Practitioner/{clinician.id}"
    assert r["note"] == [{"text": "Seen ECG"}]


def test_declined_maps_to_revoked(client, coordinator, auth_headers, create_referral):
    ref = create_referral()
    client.post(
        f"/api/v1/referrals/{ref['id']}/transitions",
        json={"action": "decline", "reason": "Not indicated"},
        headers=auth_headers(coordinator),
    )
    r = client.get(
        f"/api/v1/fhir/ServiceRequest/{ref['id']}", headers=auth_headers(coordinator)
    ).json()
    assert r["status"] == "revoked"
