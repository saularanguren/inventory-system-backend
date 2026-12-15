import enum
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel

from app.models import Currency, PaymentCurrency, PaymentMethod

class InventoryValue(BaseModel):
    base_currency: Currency
    usd: Decimal | None
    eur: Decimal | None
    usdt: Decimal | None
    bs: Decimal | None

class DashboardSummary(BaseModel):
    active_products: int
    low_stock_products: int
    inventory_value: InventoryValue | None  # solo se envía al ADMIN
    rates_updated_at: datetime      | None  # antigüedad de las tasas usadas


class SalesPeriod(enum.StrEnum):
    TODAY = "today"
    WEEK  = "week"   # los últimos 7 días, contando hoy
    MONTH = "month"  # desde el día 1 del mes hasta hoy


class DaySales(BaseModel):
    day: date
    sales_count: int
    total_usd: Decimal | None  # None = a alguna venta de ese día le falta la tasa
    total_eur: Decimal | None
    total_usdt: Decimal | None
    total_bs: Decimal


class MethodTotal(BaseModel):
    method: PaymentMethod
    currency: PaymentCurrency
    payments_count: int
    amount: Decimal  # en la moneda del pago
    amount_bs: Decimal


class SalesPeriodSummary(BaseModel):
    period: SalesPeriod
    date_from: date
    date_to: date
    sales_count: int
    total_usd: Decimal | None
    total_eur: Decimal | None
    total_usdt: Decimal | None
    total_bs: Decimal
    by_day: list[DaySales]
    by_method: list[MethodTotal]