from fastapi import APIRouter

from app.dependencies import CurrentUser, DbSession
from app.models import Role
from app.schemas.dashboard import DashboardSummary
from app.services.dashboard import build_summary

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

@router.get("/summary", response_model=DashboardSummary)
def summary(db: DbSession, current_user: CurrentUser):
    # El valor en dinero del inventario es solo para el ADMIN
    return build_summary(db, include_value=current_user.role == Role.ADMIN)