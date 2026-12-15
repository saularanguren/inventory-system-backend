from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import Date, cast, func, literal_column, select
from sqlalchemy.orm import Session

from app.models import Currency, Product, Sale, SalePayment
from app.schemas.dashboard import (
    DashboardSummary,
    DaySales,
    InventoryValue,
    MethodTotal,
    SalesPeriod,
    SalesPeriodSummary,
)
from app.services.exchange_rates import get_latest_rates
from app.services.inventory_config import get_config

CENTS = Decimal("0.01")

# Regla de "stock bajo": en el mínimo o por debajo (se reutilizará en las notificaciones)
LOW_STOCK = Product.stock_quantity <= Product.min_stock

def _money(value: Decimal) -> Decimal:
    return value.quantize(CENTS, rounding=ROUND_HALF_UP)

def _inventory_value(
    db: Session, total: Decimal
) -> tuple[InventoryValue, datetime | None]:
    base = get_config(db).preferred_currency
    rates = get_latest_rates(db)

    # Valor en bolívares: total (en la moneda base) x tasa de esa moneda
    value_bs = total * rates[base].rate if base in rates else None

    def convert(currency: Currency) -> Decimal | None:
        if currency == base:
            return _money(total)  # ya está en esa moneda, sin conversiones
        if value_bs is None or currency not in rates:
            return None
        return _money(value_bs / rates[currency].rate)

    value = InventoryValue(
        base_currency=base,
        usd=convert(Currency.USD),
        eur=convert(Currency.EUR),
        usdt=convert(Currency.USDT),
        bs=_money(value_bs) if value_bs is not None else None,
    )
    rates_updated_at = min((r.fetched_at for r in rates.values()), default=None)
    return value, rates_updated_at

def build_summary(db: Session, include_value: bool) -> DashboardSummary:
    # Una sola consulta calcula los tres números
    active, low, total = db.execute(
        select(
            func.count(Product.id),
            func.count(Product.id).filter(LOW_STOCK),
            func.coalesce(func.sum(Product.price * Product.stock_quantity), 0),
        ).where(Product.is_active.is_(True))
    ).one()

    value, rates_updated_at = None, None
    if include_value:
        value, rates_updated_at = _inventory_value(db, Decimal(total))

    return DashboardSummary(
        active_products=active,
        low_stock_products=low,
        inventory_value=value,
        rates_updated_at=rates_updated_at,
    )

CARACAS = ZoneInfo("America/Caracas")
# La zona va escrita dentro de la consulta (no como parámetro) para que SELECT y
# GROUP BY usen exactamente la misma expresión
CARACAS_SQL = literal_column("'America/Caracas'")


def _period_range(period: SalesPeriod) -> tuple[date, date]:
    """Primer y último día del período, en hora de Venezuela."""
    today = datetime.now(CARACAS).date()
    if period == SalesPeriod.TODAY:
        return today, today
    if period == SalesPeriod.WEEK:
        return today - timedelta(days=6), today
    return today.replace(day=1), today


def build_sales_summary(db: Session, period: SalesPeriod) -> SalesPeriodSummary:
    first, last = _period_range(period)
    # Desde la medianoche del primer día hasta la medianoche posterior al último
    start = datetime.combine(first, time.min, tzinfo=CARACAS)
    end = datetime.combine(last + timedelta(days=1), time.min, tzinfo=CARACAS)
    in_range = (Sale.created_at >= start, Sale.created_at < end)

    # Ventas por día: se agrupa por la fecha de Venezuela, no la de UTC
    day = cast(func.timezone(CARACAS_SQL, Sale.created_at), Date)
    day_rows = {
        row.day: row
        for row in db.execute(
            select(
                day.label("day"),
                func.count(Sale.id).label("sales_count"),
                func.sum(Sale.total_bs).label("total_bs"),
            )
            .where(*in_range)
            .group_by(day)
        )
    }

    # La lista incluye también los días sin ventas, con ceros
    by_day = []
    current = first
    while current <= last:
        row = day_rows.get(current)
        by_day.append(
            DaySales(
                day=current,
                sales_count=row.sales_count if row else 0,
                total_bs=row.total_bs if row else Decimal("0"),
            )
        )
        current += timedelta(days=1)

    # Pagos recibidos por método y moneda, de mayor a menor en Bs
    amount_bs_sum = func.sum(SalePayment.amount_bs)
    by_method = [
        MethodTotal(
            method=row.method,
            currency=row.currency,
            payments_count=row.payments_count,
            amount=row.amount,
            amount_bs=row.amount_bs,
        )
        for row in db.execute(
            select(
                SalePayment.method,
                SalePayment.currency,
                func.count(SalePayment.id).label("payments_count"),
                func.sum(SalePayment.amount).label("amount"),
                amount_bs_sum.label("amount_bs"),
            )
            .join(Sale, Sale.id == SalePayment.sale_id)
            .where(*in_range)
            .group_by(SalePayment.method, SalePayment.currency)
            .order_by(amount_bs_sum.desc())
        )
    ]

    return SalesPeriodSummary(
        period=period,
        date_from=first,
        date_to=last,
        sales_count=sum(d.sales_count for d in by_day),
        total_bs=sum((d.total_bs for d in by_day), Decimal("0")),
        by_day=by_day,
        by_method=by_method,
    )