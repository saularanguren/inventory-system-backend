from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator, Field

from app.models import Currency

ProductName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=150)
]
# Dinero: no negativo, hasta 12 dígitos y como máximo 2 decimales
Price = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]

class ProductCreate(BaseModel):
    name: ProductName
    description: str | None = Field(default=None, max_length=2000)
    category_id: int
    price: Price
    stock_quantity: int = Field(default=0, ge=0)
    # Si se omite, se usa el valor por defecto de Config_Inventory
    min_stock: int | None = Field(default=None, ge=0)
    model_config = ConfigDict(extra="forbid")

class ProductUpdate(BaseModel):
    name: ProductName | None = None
    description: str | None = Field(default=None, max_length=2000)
    category_id: int | None = None
    price: Price | None = None
    stock_quantity: int | None = Field(default=None, ge=0)
    min_stock: int | None = Field(default=None, ge=0)
    is_active: bool | None = None
    model_config = ConfigDict(extra="forbid")

    @field_validator(
        "name",
        "category_id",
        "price",
        "stock_quantity",
        "min_stock",
        "is_active",
    )
    @classmethod
    def not_null(cls, value):
        # Pueden omitirse, pero no enviarse como null (la descripción sí puede)
        if value is None:
            raise ValueError("No puede ser null")
        return value

class ProductOut(BaseModel):
    id: int
    sku: str
    name: str
    description: str | None
    category_id: int
    category_name: str
    price: Decimal
    price_currency: Currency
    price_bs: Decimal | None
    stock_quantity: int
    min_stock: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

class ProductList(BaseModel):
    items: list[ProductOut]
    total: int
    page: int
    page_size: int
    # Moneda y tasa con las que se calculó el price_bs de todos los items
    currency: Currency
    rate: Decimal | None
    rate_fetched_at: datetime | None