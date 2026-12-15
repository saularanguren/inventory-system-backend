from fastapi import APIRouter, Depends

from app.dependencies import CurrentUser, DbSession, get_current_user
from app.models import Role
from app.schemas.dashboard import DashboardSummary, SalesPeriod, SalesPeriodSummary
from app.services.dashboard import build_sales_summary, build_summary

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def summary(db: DbSession, current_user: CurrentUser):
    # El valor en dinero del inventario es solo para el ADMIN
    return build_summary(db, include_value=current_user.role == Role.ADMIN)


@router.get(
    "/sales",
    response_model=SalesPeriodSummary,
    dependencies=[Depends(get_current_user)],  # ADMIN y EMPLOYEE
)
def sales_summary(db: DbSession, period: SalesPeriod = SalesPeriod.TODAY):
    return build_sales_summary(db, period)