from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import Currency


class InventoryConfigOut(BaseModel):
    default_min_stock: int
    preferred_currency: Currency
    tax_rate: Decimal
    discount_enabled: bool
    discount_percent: Decimal
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InventoryConfigUpdate(BaseModel):
    default_min_stock: int = Field(ge=0, le=1_000_000)
    preferred_currency: Currency
    tax_rate: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)
    discount_enabled: bool
    discount_percent: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)

    @model_validator(mode="after")
    def discount_needs_percent(self):
        # Un descuento activado con 0 % no tendría sentido
        if self.discount_enabled and self.discount_percent <= 0:
            raise ValueError(
                "El porcentaje de descuento debe ser mayor que 0 para activar los descuentos"
            )
        return self