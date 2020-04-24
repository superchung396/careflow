"""Referral lifecycle rules.

This module is deliberately free of I/O so the rules can be unit tested
exhaustively and reused by the API, the worker and the seed script.

    received ──triage──▶ triaged ──schedule──▶ scheduled ──complete──▶ completed
       │                  │  ▲                    │
       │                  │  └────unschedule──────┤  (appointment cancelled / no-show)
       ├──decline─────────┴──▶ declined           │
       └──cancel──────────┴───────────────────────┴──▶ cancelled
"""

import enum
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.domain.roles import Role
from app.errors import InvalidTransitionError
from app.permissions import Permission, has_permission


class ReferralStatus(enum.StrEnum):
    RECEIVED = "received"
    TRIAGED = "triaged"
    SCHEDULED = "scheduled"
    COMPLETED = "completed"
    DECLINED = "declined"
    CANCELLED = "cancelled"


class Priority(enum.StrEnum):
    ROUTINE = "routine"
    URGENT = "urgent"
    EMERGENT = "emergent"


class Action(enum.StrEnum):
    TRIAGE = "triage"
    SCHEDULE = "schedule"
    UNSCHEDULE = "unschedule"
    COMPLETE = "complete"
    DECLINE = "decline"
    CANCEL = "cancel"


TERMINAL = frozenset({ReferralStatus.COMPLETED, ReferralStatus.DECLINED, ReferralStatus.CANCELLED})

TRANSITIONS: dict[Action, tuple[frozenset[ReferralStatus], ReferralStatus]] = {
    Action.TRIAGE: (frozenset({ReferralStatus.RECEIVED}), ReferralStatus.TRIAGED),
    Action.SCHEDULE: (frozenset({ReferralStatus.TRIAGED}), ReferralStatus.SCHEDULED),
    Action.UNSCHEDULE: (frozenset({ReferralStatus.SCHEDULED}), ReferralStatus.TRIAGED),
    Action.COMPLETE: (frozenset({ReferralStatus.SCHEDULED}), ReferralStatus.COMPLETED),
    Action.DECLINE: (
        frozenset({ReferralStatus.RECEIVED, ReferralStatus.TRIAGED}),
        ReferralStatus.DECLINED,
    ),
    Action.CANCEL: (
        frozenset({ReferralStatus.RECEIVED, ReferralStatus.TRIAGED, ReferralStatus.SCHEDULED}),
        ReferralStatus.CANCELLED,
    ),
}

# Actions that a user triggers directly via the transitions endpoint. SCHEDULE
# and UNSCHEDULE happen as side effects of appointment booking / outcomes.
USER_ACTIONS: dict[Action, Permission] = {
    Action.TRIAGE: Permission.REFERRAL_TRIAGE,
    Action.COMPLETE: Permission.REFERRAL_COMPLETE,
    Action.DECLINE: Permission.REFERRAL_DECLINE,
    Action.CANCEL: Permission.REFERRAL_CANCEL,
}

REASON_REQUIRED = frozenset({Action.DECLINE, Action.CANCEL})


def next_status(current: ReferralStatus, action: Action) -> ReferralStatus:
    sources, target = TRANSITIONS[action]
    if current not in sources:
        raise InvalidTransitionError(
            f"Cannot {action.value} a referral that is {current.value}",
            details={"status": current.value, "action": action.value},
        )
    return target


def available_actions(current: ReferralStatus, role: Role) -> list[Action]:
    """User-triggerable actions valid from ``current`` for ``role`` (for UI hints)."""
    return [
        action
        for action, permission in USER_ACTIONS.items()
        if current in TRANSITIONS[action][0] and has_permission(role, permission)
    ]


# ---------------------------------------------------------------------------
# SLA: time from receipt to a booked appointment.
# ---------------------------------------------------------------------------

SLA_TARGETS: dict[Priority, timedelta] = {
    Priority.EMERGENT: timedelta(hours=24),
    Priority.URGENT: timedelta(hours=72),
    Priority.ROUTINE: timedelta(days=14),
}
AT_RISK_FRACTION = 0.25  # last quarter of the window


class SlaState(enum.StrEnum):
    ON_TRACK = "on_track"
    AT_RISK = "at_risk"
    BREACHED = "breached"
    MET = "met"
    NOT_APPLICABLE = "not_applicable"


@dataclass(frozen=True)
class SlaStatus:
    state: SlaState
    due_at: datetime
    remaining_seconds: int | None  # negative once breached; None when resolved


def sla_due_at(received_at: datetime, priority: Priority) -> datetime:
    return received_at + SLA_TARGETS[priority]


def evaluate_sla(
    *,
    priority: Priority,
    status: ReferralStatus,
    received_at: datetime,
    first_scheduled_at: datetime | None,
    now: datetime,
) -> SlaStatus:
    due = sla_due_at(received_at, priority)
    if first_scheduled_at is not None:
        state = SlaState.MET if first_scheduled_at <= due else SlaState.BREACHED
        return SlaStatus(state, due, None)
    if status in TERMINAL:
        # Declined / cancelled before being scheduled: the clock no longer applies.
        return SlaStatus(SlaState.NOT_APPLICABLE, due, None)
    remaining = due - now
    seconds = int(remaining.total_seconds())
    if seconds < 0:
        return SlaStatus(SlaState.BREACHED, due, seconds)
    if remaining <= SLA_TARGETS[priority] * AT_RISK_FRACTION:
        return SlaStatus(SlaState.AT_RISK, due, seconds)
    return SlaStatus(SlaState.ON_TRACK, due, seconds)
