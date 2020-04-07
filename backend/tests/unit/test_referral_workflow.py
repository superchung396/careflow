from datetime import UTC, datetime, timedelta

import pytest

from app.domain.referral_workflow import (
    TERMINAL,
    TRANSITIONS,
    Action,
    Priority,
    ReferralStatus,
    SlaState,
    available_actions,
    evaluate_sla,
    next_status,
    sla_due_at,
)
from app.errors import InvalidTransitionError
from app.models.user import Role

T0 = datetime(2026, 3, 2, 9, 0, tzinfo=UTC)
S = ReferralStatus


@pytest.mark.parametrize(
    ("current", "action", "expected"),
    [
        (S.RECEIVED, Action.TRIAGE, S.TRIAGED),
        (S.TRIAGED, Action.SCHEDULE, S.SCHEDULED),
        (S.SCHEDULED, Action.UNSCHEDULE, S.TRIAGED),
        (S.SCHEDULED, Action.COMPLETE, S.COMPLETED),
        (S.RECEIVED, Action.DECLINE, S.DECLINED),
        (S.TRIAGED, Action.DECLINE, S.DECLINED),
        (S.RECEIVED, Action.CANCEL, S.CANCELLED),
        (S.SCHEDULED, Action.CANCEL, S.CANCELLED),
    ],
)
def test_valid_transitions(current, action, expected):
    assert next_status(current, action) == expected


def test_every_invalid_transition_raises():
    """Exhaustively check the complement of the transition table."""
    for action, (sources, _) in TRANSITIONS.items():
        for status in ReferralStatus:
            if status in sources:
                continue
            with pytest.raises(InvalidTransitionError):
                next_status(status, action)


def test_terminal_states_have_no_exits():
    for status in TERMINAL:
        for action in Action:
            with pytest.raises(InvalidTransitionError):
                next_status(status, action)


def test_cannot_complete_without_scheduling():
    with pytest.raises(InvalidTransitionError, match="complete"):
        next_status(S.TRIAGED, Action.COMPLETE)


def test_available_actions_respect_role():
    assert set(available_actions(S.RECEIVED, Role.COORDINATOR)) == {
        Action.TRIAGE,
        Action.DECLINE,
        Action.CANCEL,
    }
    assert available_actions(S.RECEIVED, Role.CLINICIAN) == [Action.DECLINE]
    assert available_actions(S.SCHEDULED, Role.CLINICIAN) == [Action.COMPLETE]
    assert Action.COMPLETE not in available_actions(S.SCHEDULED, Role.COORDINATOR)
    assert available_actions(S.COMPLETED, Role.ADMIN) == []


def test_internal_actions_never_offered_to_users():
    for status in ReferralStatus:
        acts = available_actions(status, Role.ADMIN)
        assert Action.SCHEDULE not in acts
        assert Action.UNSCHEDULE not in acts


@pytest.mark.parametrize(
    ("priority", "hours"),
    [(Priority.EMERGENT, 24), (Priority.URGENT, 72), (Priority.ROUTINE, 14 * 24)],
)
def test_sla_due_dates(priority, hours):
    assert sla_due_at(T0, priority) == T0 + timedelta(hours=hours)


def _sla(priority=Priority.URGENT, status=S.TRIAGED, scheduled=None, now=T0):
    return evaluate_sla(
        priority=priority,
        status=status,
        received_at=T0,
        first_scheduled_at=scheduled,
        now=now,
    )


def test_sla_on_track_then_at_risk_then_breached():
    assert _sla(now=T0 + timedelta(hours=1)).state == SlaState.ON_TRACK
    # Urgent window is 72h; last 25% (18h) is at-risk.
    assert _sla(now=T0 + timedelta(hours=53, minutes=59)).state == SlaState.ON_TRACK
    assert _sla(now=T0 + timedelta(hours=54)).state == SlaState.AT_RISK
    breached = _sla(now=T0 + timedelta(hours=73))
    assert breached.state == SlaState.BREACHED
    assert breached.remaining_seconds == -3600


def test_sla_met_or_breached_once_scheduled():
    met = _sla(status=S.SCHEDULED, scheduled=T0 + timedelta(hours=70), now=T0 + timedelta(days=9))
    assert met.state == SlaState.MET
    assert met.remaining_seconds is None
    late = _sla(status=S.COMPLETED, scheduled=T0 + timedelta(hours=80))
    assert late.state == SlaState.BREACHED


def test_sla_not_applicable_when_closed_unscheduled():
    assert _sla(status=S.DECLINED, now=T0 + timedelta(days=30)).state == SlaState.NOT_APPLICABLE
    assert _sla(status=S.CANCELLED).state == SlaState.NOT_APPLICABLE


def test_rescheduled_referral_keeps_first_schedule_for_sla():
    # Back in TRIAGED after a no-show, but first_scheduled_at was on time.
    result = _sla(status=S.TRIAGED, scheduled=T0 + timedelta(hours=10), now=T0 + timedelta(days=5))
    assert result.state == SlaState.MET
