from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import require
from app.db import get_db
from app.models.user import User
from app.permissions import Permission
from app.schemas.dashboard import DashboardOut
from app.services import dashboard

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardOut, summary="Operational metrics")
def get_dashboard(
    db: Session = Depends(get_db),
    _: User = Depends(require(Permission.DASHBOARD_READ)),
) -> DashboardOut:
    return dashboard.build(db)
