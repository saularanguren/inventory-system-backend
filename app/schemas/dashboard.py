from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel

from app.models import Currency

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