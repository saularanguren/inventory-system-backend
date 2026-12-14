from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.models import Currency

class RateOut(BaseModel):
    currency: Currency
    rate: Decimal
    source: str
    fetched_at: datetime

    model_config = ConfigDict(from_attributes=True)

class RefreshResult(BaseModel):
    results: dict[str, str]
    rates: list[RateOut]