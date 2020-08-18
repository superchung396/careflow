"""Guard against N+1 regressions on list endpoints."""

from contextlib import contextmanager

from sqlalchemy import event


@contextmanager
def count_queries(engine):
    counter = {"n": 0}

    def _before(*_args, **_kwargs):
        counter["n"] += 1

    event.listen(engine, "before_cursor_execute", _before)
    try:
        yield counter
    finally:
        event.remove(engine, "before_cursor_execute", _before)


def test_worklist_query_count_is_constant(
    engine, client, coordinator, auth_headers, create_referral
):
    h = auth_headers(coordinator)
    for _ in range(3):
        create_referral()
    with count_queries(engine) as small:
        assert client.get("/api/v1/referrals", headers=h).status_code == 200
    for _ in range(7):
        create_referral()
    with count_queries(engine) as large:
        resp = client.get("/api/v1/referrals", headers=h)
    assert resp.json()["total"] == 10
    # current user + COUNT + page SELECT (patient/clinician are joined eagerly)
    assert 2 <= small["n"] == large["n"] <= 4


def test_task_worklist_query_count(engine, client, coordinator, auth_headers, create_referral):
    h = auth_headers(coordinator)
    for _ in range(4):
        ref = create_referral()
        client.post(
            f"/api/v1/referrals/{ref['id']}/transitions", json={"action": "triage"}, headers=h
        )
    with count_queries(engine) as n:
        resp = client.get("/api/v1/tasks", headers=h)
    assert resp.json()["total"] == 4
    assert 2 <= n["n"] <= 4
