from datetime import UTC, datetime, timedelta

from app.models.user import Role


def test_create_update_and_complete_task(
    client, coordinator, clinician, auth_headers, create_referral
):
    ref = create_referral()
    h = auth_headers(coordinator)
    due = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    resp = client.post(
        f"/api/v1/referrals/{ref['id']}/tasks",
        json={"title": "Request prior imaging", "assignee_id": str(clinician.id), "due_at": due},
        headers=h,
    )
    assert resp.status_code == 201, resp.text
    task = resp.json()
    assert task["status"] == "open"
    assert task["overdue"] is False

    done = client.patch(
        f"/api/v1/tasks/{task['id']}", json={"status": "done"}, headers=auth_headers(clinician)
    )
    assert done.status_code == 200
    assert done.json()["completed_at"] is not None

    reopened = client.patch(f"/api/v1/tasks/{task['id']}", json={"status": "open"}, headers=h)
    assert reopened.json()["completed_at"] is None


def test_clinician_cannot_edit_someone_elses_task(
    client, coordinator, clinician, auth_headers, create_referral
):
    ref = create_referral()
    task = client.post(
        f"/api/v1/referrals/{ref['id']}/tasks",
        json={"title": "Coordinator-only task", "assignee_id": str(coordinator.id)},
        headers=auth_headers(coordinator),
    ).json()
    resp = client.patch(
        f"/api/v1/tasks/{task['id']}", json={"status": "done"}, headers=auth_headers(clinician)
    )
    assert resp.status_code == 403


def test_overdue_worklist(client, coordinator, auth_headers, create_referral):
    ref = create_referral()
    h = auth_headers(coordinator)
    past = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    future = (datetime.now(UTC) + timedelta(hours=2)).isoformat()
    for title, due in (("Overdue call", past), ("Upcoming call", future)):
        client.post(
            f"/api/v1/referrals/{ref['id']}/tasks",
            json={"title": title, "assignee_id": str(coordinator.id), "due_at": due},
            headers=h,
        )
    mine = client.get("/api/v1/tasks", headers=h).json()
    assert [t["title"] for t in mine["items"]] == ["Overdue call", "Upcoming call"]
    assert mine["items"][0]["overdue"] is True
    assert mine["items"][0]["referral_reference"] == ref["reference"]

    overdue = client.get("/api/v1/tasks", params={"overdue": True}, headers=h).json()
    assert overdue["total"] == 1


def test_invalid_assignee_and_blank_title(
    client, coordinator, make_user, auth_headers, create_referral
):
    ref = create_referral()
    h = auth_headers(coordinator)
    inactive = make_user(Role.COORDINATOR, is_active=False)
    resp = client.post(
        f"/api/v1/referrals/{ref['id']}/tasks",
        json={"title": "Something", "assignee_id": str(inactive.id)},
        headers=h,
    )
    assert resp.status_code == 422
    resp = client.post(f"/api/v1/referrals/{ref['id']}/tasks", json={"title": "      "}, headers=h)
    assert resp.status_code == 422
