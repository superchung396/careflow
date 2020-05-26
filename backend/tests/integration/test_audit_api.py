def test_audit_requires_admin(client, coordinator, auth_headers):
    assert client.get("/api/v1/audit", headers=auth_headers(coordinator)).status_code == 403


def test_audit_filters_and_keyset_pagination(
    client, admin, coordinator, auth_headers, create_referral
):
    refs = [create_referral() for _ in range(3)]
    h = auth_headers(admin)
    page1 = client.get(
        "/api/v1/audit", params={"action": "referral.create", "limit": 2}, headers=h
    ).json()
    assert len(page1["items"]) == 2
    assert page1["next_before_id"] is not None
    assert all(i["actor_name"] == "Casey Coordinator" for i in page1["items"])
    page2 = client.get(
        "/api/v1/audit",
        params={"action": "referral.create", "limit": 2, "before_id": page1["next_before_id"]},
        headers=h,
    ).json()
    assert len(page2["items"]) == 1
    assert page2["next_before_id"] is None
    seen = {i["entity_id"] for i in page1["items"] + page2["items"]}
    assert seen == {r["id"] for r in refs}

    prefix = client.get(
        "/api/v1/audit", params={"action": "referral.*", "entity_id": refs[0]["id"]}, headers=h
    ).json()
    assert [i["action"] for i in prefix["items"]] == ["referral.create"]


def test_audit_entries_capture_request_id(client, admin, coordinator, auth_headers, make_patient):
    p = make_patient()
    client.get(
        f"/api/v1/patients/{p.id}",
        headers={**auth_headers(coordinator), "X-Request-ID": "trace-12345678"},
    )
    entries = client.get(
        "/api/v1/audit", params={"entity_id": str(p.id)}, headers=auth_headers(admin)
    ).json()["items"]
    assert entries[0]["request_id"] == "trace-12345678"
    assert entries[0]["ip_address"] is not None
