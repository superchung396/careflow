from datetime import date, datetime

from pydantic import BaseModel


class SlaSummary(BaseModel):
    breached_open: int
    at_risk: int
    scheduled_last_30d: int
    met_rate_last_30d: float | None
    median_hours_to_schedule: float | None
    p90_hours_to_schedule: float | None


class DailyCount(BaseModel):
    day: date
    count: int


class DashboardOut(BaseModel):
    generated_at: datetime
    by_status: dict[str, int]
    open_by_priority: dict[str, int]
    open_by_specialty: dict[str, int]
    sla: SlaSummary
    overdue_tasks: int
    intake_last_14d: list[DailyCount]
    notifications_pending: int
    notifications_dead: int
