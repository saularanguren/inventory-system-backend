from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Currency, Product
from app.schemas.dashboard import DashboardSummary, InventoryValue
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