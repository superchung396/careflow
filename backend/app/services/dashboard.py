"""Operational metrics computed in SQL (aggregates, percentiles, time series)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import Date, case, cast, func, literal_column, select
from sqlalchemy.orm import Session

from app.domain.referral_workflow import TERMINAL, SlaState
from app.models.base import utcnow
from app.models.notification import Notification, NotificationStatus
from app.models.referral import Referral
from app.models.task import CareTask, TaskStatus
from app.schemas.dashboard import DailyCount, DashboardOut, SlaSummary
from app.services.referrals import sla_condition

WINDOW_DAYS = 30


def build(db: Session, now: datetime | None = None) -> DashboardOut:
    now = now or utcnow()
    terminal = [s.value for s in TERMINAL]
    open_filter = Referral.status.not_in(terminal)

    by_status = dict(
        db.execute(select(Referral.status, func.count()).group_by(Referral.status)).all()
    )
    open_by_priority = dict(
        db.execute(
            select(Referral.priority, func.count()).where(open_filter).group_by(Referral.priority)
        ).all()
    )
    open_by_specialty = dict(
        db.execute(
            select(Referral.specialty, func.count())
            .where(open_filter)
            .group_by(Referral.specialty)
            .order_by(func.count().desc())
        ).all()
    )

    breached_open = db.scalar(
        select(func.count()).where(
            open_filter,
            Referral.first_scheduled_at.is_(None),
            sla_condition(SlaState.BREACHED, now),
        )
    )
    at_risk = db.scalar(select(func.count()).where(sla_condition(SlaState.AT_RISK, now)))

    window_start = now - timedelta(days=WINDOW_DAYS)
    hours_to_schedule = (
        func.extract("epoch", Referral.first_scheduled_at - Referral.received_at) / 3600.0
    )
    sched = db.execute(
        select(
            func.count(),
            func.sum(case((Referral.first_scheduled_at <= Referral.sla_due_at, 1), else_=0)),
            func.percentile_cont(0.5).within_group(hours_to_schedule),
            func.percentile_cont(0.9).within_group(hours_to_schedule),
        ).where(Referral.first_scheduled_at >= window_start)
    ).one()
    scheduled_count, met_count, p50, p90 = sched

    overdue_tasks = db.scalar(
        select(func.count()).where(CareTask.status == TaskStatus.OPEN, CareTask.due_at < now)
    )

    # Daily intake for the last 14 days, including zero days (generate_series).
    today = now.astimezone(UTC).date()
    day = (
        func.generate_series(
            cast(today - timedelta(days=13), Date),
            cast(today, Date),
            literal_column("interval '1 day'"),
        )
        .table_valued("d")
        .render_derived(name="days")
    )
    day_col = cast(day.c.d, Date)
    intake = db.execute(
        select(day_col, func.count(Referral.id))
        .select_from(day)
        .outerjoin(Referral, cast(func.timezone("UTC", Referral.received_at), Date) == day_col)
        .group_by(day_col)
        .order_by(day_col)
    ).all()

    outbox = dict(
        db.execute(
            select(Notification.status, func.count())
            .where(Notification.status != NotificationStatus.SENT)
            .group_by(Notification.status)
        ).all()
    )

    return DashboardOut(
        generated_at=now,
        by_status={str(k): v for k, v in by_status.items()},
        open_by_priority={str(k): v for k, v in open_by_priority.items()},
        open_by_specialty=open_by_specialty,
        sla=SlaSummary(
            breached_open=breached_open or 0,
            at_risk=at_risk or 0,
            scheduled_last_30d=scheduled_count or 0,
            met_rate_last_30d=(met_count / scheduled_count) if scheduled_count else None,
            median_hours_to_schedule=round(p50, 1) if p50 is not None else None,
            p90_hours_to_schedule=round(p90, 1) if p90 is not None else None,
        ),
        overdue_tasks=overdue_tasks or 0,
        intake_last_14d=[DailyCount(day=d, count=c) for d, c in intake],
        notifications_pending=outbox.get(NotificationStatus.PENDING, 0),
        notifications_dead=outbox.get(NotificationStatus.DEAD, 0),
    )
