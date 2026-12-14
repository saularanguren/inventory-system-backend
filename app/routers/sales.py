from datetime import date, datetime, time, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import joinedload, selectinload

from app.dependencies import (
    CurrentUser,
    DbSession,
    get_current_admin,
    get_current_user,
)
from app.models import Sale, SaleChannel, SaleStatus, SaleStatusHistory
from app.schemas.sale import (
    SaleCreate,
    SaleDeleteResult,
    SaleList,
    SaleOut,
    SaleStatusUpdate,
    SaleSummary,
)
from app.services.sales import SaleError, change_status, create_sale, delete_sale

router = APIRouter(
    prefix="/sales",
    tags=["Sales"],
    dependencies=[Depends(get_current_user)],  # todos los usuarios autenticados
)

CARACAS = ZoneInfo("America/Caracas")

# Para el detalle: todo lo relacionado, cargado de una vez
DETAIL_OPTIONS = (
    joinedload(Sale.user),
    selectinload(Sale.items),
    selectinload(Sale.payments),
    selectinload(Sale.history).joinedload(SaleStatusHistory.changed_by),
)


def _day_start(day: date) -> datetime:
    """Medianoche de ese día en hora de Venezuela."""
    return datetime.combine(day, time.min, tzinfo=CARACAS)


def _get_or_404(db: DbSession, sale_id: int) -> Sale:
    sale = db.scalar(
        select(Sale).options(*DETAIL_OPTIONS).where(Sale.id == sale_id)
    )
    if sale is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Venta no encontrada"
        )
    return sale


@router.post("", response_model=SaleOut, status_code=status.HTTP_201_CREATED)
def register_sale(data: SaleCreate, db: DbSession, current_user: CurrentUser):
    try:
        sale = create_sale(db, current_user, data)
    except SaleError as exc:
        db.rollback()  # libera los bloqueos de los productos
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    return _get_or_404(db, sale.id)


@router.get("", response_model=SaleList)
def list_sales(
    db: DbSession,
    q: str | None = None,
    sale_status: Annotated[SaleStatus | None, Query(alias="status")] = None,
    channel: SaleChannel | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    filters = []
    if q:
        filters.append(
            or_(
                Sale.code.icontains(q, autoescape=True),
                Sale.customer_name.icontains(q, autoescape=True),
                Sale.customer_document.icontains(q, autoescape=True),
            )
        )
    if sale_status is not None:
        filters.append(Sale.status == sale_status)
    if channel is not None:
        filters.append(Sale.channel == channel)
    if date_from is not None:
        filters.append(Sale.created_at >= _day_start(date_from))
    if date_to is not None:
        # "hasta" incluye todo ese día: se compara con la medianoche siguiente
        filters.append(Sale.created_at < _day_start(date_to + timedelta(days=1)))

    total = db.scalar(select(func.count()).select_from(Sale).where(*filters))
    sales = db.scalars(
        select(Sale)
        .options(joinedload(Sale.user))
        .where(*filters)
        .order_by(Sale.created_at.desc(), Sale.id.desc())
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).all()

    return SaleList(
        items=[SaleSummary.model_validate(s) for s in sales],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{sale_id}", response_model=SaleOut)
def read_sale(sale_id: int, db: DbSession):
    return _get_or_404(db, sale_id)

@router.patch("/{sale_id}/status", response_model=SaleOut)
def update_sale_status(
    sale_id: int, data: SaleStatusUpdate, db: DbSession, current_user: CurrentUser
):
    try:
        change_status(db, sale_id, current_user, data.status, data.note)
    except SaleError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    return _get_or_404(db, sale_id)


@router.delete(
    "/{sale_id}",
    response_model=SaleDeleteResult,
    dependencies=[Depends(get_current_admin)],
)
def remove_sale(sale_id: int, db: DbSession, restock: bool = False):
    try:
        return delete_sale(db, sale_id, restock)
    except SaleError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=exc.message)