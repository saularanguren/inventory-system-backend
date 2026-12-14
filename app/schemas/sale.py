from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.models.enums import ALLOWED_PAYMENT_CURRENCIES
from app.models import Currency, PaymentMethod, SaleChannel, SaleStatus, PaymentCurrency

Amount = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]


# ---------- Lo que envía el cliente ----------


class SaleItemIn(BaseModel):
    product_id: int
    quantity: int = Field(ge=1, le=100_000)


class SalePaymentIn(BaseModel):
    method: PaymentMethod
    currency: PaymentCurrency  # moneda en la que pagó el cliente
    amount: Amount  # monto en esa moneda


class SaleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    channel: SaleChannel
    customer_name: str | None = Field(default=None, max_length=100)
    customer_document: str | None = Field(default=None, max_length=30)
    customer_phone: str | None = Field(default=None, max_length=30)
    delivery_address: str | None = Field(default=None, max_length=255)
    apply_discount: bool = False
    items: list[SaleItemIn] = Field(min_length=1, max_length=100)
    payments: list[SalePaymentIn] = Field(min_length=1, max_length=10)

    @field_validator(
        "customer_name",
        "customer_document",
        "customer_phone",
        "delivery_address",
        mode="before",
    )
    @classmethod
    def blank_to_none(cls, value):
        # Un campo vacío o con solo espacios cuenta como "no enviado"
        if isinstance(value, str):
            return value.strip() or None
        return value

    @model_validator(mode="after")
    def check_rules(self):
        if self.channel == SaleChannel.ONLINE and not (
            self.customer_phone and self.delivery_address
        ):
            raise ValueError(
                "Las ventas online requieren teléfono y dirección de entrega"
            )

        seen = set()
        for payment in self.payments:
            if payment.currency not in ALLOWED_PAYMENT_CURRENCIES[payment.method]:
                raise ValueError(
                    f"{payment.method.value} no admite pagos en {payment.currency.value}"
                )
            key = (payment.method, payment.currency)
            if key in seen:
                raise ValueError(
                    "No repitas el mismo método con la misma moneda: suma los montos en un solo pago"
                )
            seen.add(key)
        return self


# ---------- Lo que devuelve la API ----------


class SaleItemOut(BaseModel):
    id: int
    product_id: int | None
    product_name: str
    product_sku: str
    quantity: int
    unit_price: Decimal
    subtotal: Decimal

    model_config = ConfigDict(from_attributes=True)


class SalePaymentOut(BaseModel):
    id: int
    method: PaymentMethod
    currency: PaymentCurrency
    amount: Decimal
    exchange_rate: Decimal
    amount_bs: Decimal

    model_config = ConfigDict(from_attributes=True)


class SaleHistoryOut(BaseModel):
    id: int
    previous_status: SaleStatus | None
    new_status: SaleStatus
    changed_by_name: str
    note: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SaleSummary(BaseModel):
    id: int
    code: str
    channel: SaleChannel
    status: SaleStatus
    customer_name: str | None
    customer_document: str | None
    currency: Currency
    total: Decimal
    total_bs: Decimal
    seller_name: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SaleOut(SaleSummary):
    customer_phone: str | None
    delivery_address: str | None
    exchange_rate: Decimal
    subtotal: Decimal
    discount_percent: Decimal
    discount_amount: Decimal
    tax_rate: Decimal
    tax: Decimal
    updated_at: datetime
    items: list[SaleItemOut]
    payments: list[SalePaymentOut]
    history: list[SaleHistoryOut]


class SaleList(BaseModel):
    items: list[SaleSummary]
    total: int
    page: int
    page_size: int


class SaleStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: SaleStatus
    note: str | None = Field(default=None, max_length=255)

    @field_validator("note", mode="before")
    @classmethod
    def blank_to_none(cls, value):
        if isinstance(value, str):
            return value.strip() or None
        return value


class SaleDeleteResult(BaseModel):
    code: str
    restocked_units: int
    skipped_items: int