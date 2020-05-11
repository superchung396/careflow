from datetime import UTC, datetime, timedelta


def test_dashboard_metrics(client, coordinator, clinician, auth_headers, create_referral):
    hc = auth_headers(coordinator)
    now = datetime.now(UTC)
    create_referral(priority="routine")
    create_referral(
        priority="urgent", received_at=(now - timedelta(days=4)).isoformat()
    )  # breached
    create_referral(
        priority="urgent", received_at=(now - timedelta(hours=60)).isoformat()
    )  # at risk
    scheduled = create_referral(priority="emergent")
    client.post(
        f"/api/v1/referrals/{scheduled['id']}/transitions", json={"action": "triage"}, headers=hc
    )
    client.post(
        f"/api/v1/referrals/{scheduled['id']}/appointments",
        json={
            "clinician_id": str(clinician.id),
            "starts_at": (now + timedelta(days=1)).isoformat(),
        },
        headers=hc,
    )
    declined = create_referral(priority="routine")
    client.post(
        f"/api/v1/referrals/{declined['id']}/transitions",
        json={"action": "decline", "reason": "Duplicate"},
        headers=hc,
    )

    resp = client.get("/api/v1/dashboard", headers=auth_headers(clinician))
    assert resp.status_code == 200, resp.text
    d = resp.json()
    assert d["by_status"] == {"received": 3, "scheduled": 1, "declined": 1}
    assert d["open_by_priority"] == {"routine": 1, "urgent": 2, "emergent": 1}
    assert d["open_by_specialty"] == {"Cardiology": 4}
    assert d["sla"]["breached_open"] == 1
    assert d["sla"]["at_risk"] == 1
    assert d["sla"]["scheduled_last_30d"] == 1
    assert d["sla"]["met_rate_last_30d"] == 1.0
    assert d["sla"]["median_hours_to_schedule"] is not None
    assert len(d["intake_last_14d"]) == 14
    assert sum(day["count"] for day in d["intake_last_14d"]) == 5
    # received + scheduled emails + SMS; none delivered yet
    assert d["notifications_pending"] >= 4
