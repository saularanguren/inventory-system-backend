from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Computed,
    DateTime,
    Enum,
    ForeignKey,
    Numeric,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import ENUM
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import Currency, PaymentMethod, SaleChannel, SaleStatus, PaymentCurrency
from app.models.user import User


class Sale(Base):
    __tablename__ = "sales"
    __table_args__ = (
        CheckConstraint("subtotal >= 0", name="ck_sales_subtotal_non_negative"),
        CheckConstraint(
            "discount_amount >= 0 AND discount_amount <= subtotal",
            name="ck_sales_discount_valid",
        ),
        CheckConstraint("tax >= 0", name="ck_sales_tax_non_negative"),
        CheckConstraint("total >= 0", name="ck_sales_total_non_negative"),
        CheckConstraint("exchange_rate > 0", name="ck_sales_rate_positive"),
        # Una venta online siempre lleva teléfono y dirección de entrega
        CheckConstraint(
            "channel = 'PRESENCIAL' OR "
            "(customer_phone IS NOT NULL AND delivery_address IS NOT NULL)",
            name="ck_sales_online_delivery_data",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # Lo genera PostgreSQL a partir del id: VTA-000001, VTA-000002...
    code: Mapped[str] = mapped_column(
        String(20),
        Computed(
            "'VTA-' || lpad(CAST(id AS text), GREATEST(6, length(CAST(id AS text))), '0')",
            persisted=True,
        ),
        unique=True,
        index=True,
    )
    channel: Mapped[SaleChannel] = mapped_column(Enum(SaleChannel, name="sale_channel"))
    status: Mapped[SaleStatus] = mapped_column(
        Enum(SaleStatus, name="sale_status"), index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )

    # Datos del cliente: texto dentro de la venta, todos opcionales
    # (en una venta online, teléfono y dirección son obligatorios)
    customer_name: Mapped[str | None] = mapped_column(String(100))
    customer_document: Mapped[str | None] = mapped_column(String(30))
    customer_phone: Mapped[str | None] = mapped_column(String(30))
    delivery_address: Mapped[str | None] = mapped_column(String(255))

    # Capturas del momento de la venta: no cambian aunque cambie la configuración
    currency: Mapped[Currency] = mapped_column(
        ENUM(Currency, name="currency", create_type=False)
    )
    exchange_rate: Mapped[Decimal] = mapped_column(Numeric(20, 8))  # Bs por 1 unidad
    subtotal: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    discount_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    tax: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    total_bs: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    # Tasa de cada moneda (Bs por unidad) en el momento de la venta: así los reportes
    # en dólares, euros o USDT no cambian cuando cambian las tasas
    rate_usd: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    rate_eur: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    rate_usdt: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped[User] = relationship()
    items: Mapped[list["SaleItem"]] = relationship(
        back_populates="sale",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="SaleItem.id",
    )
    payments: Mapped[list["SalePayment"]] = relationship(
        back_populates="sale",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="SalePayment.id",
    )
    history: Mapped[list["SaleStatusHistory"]] = relationship(
        back_populates="sale",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="SaleStatusHistory.id",
    )

    @property
    def seller_name(self) -> str:
        return self.user.username


class SaleItem(Base):
    __tablename__ = "sale_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_sale_items_quantity_positive"),
        CheckConstraint("unit_price >= 0", name="ck_sale_items_price_non_negative"),
        CheckConstraint("subtotal >= 0", name="ck_sale_items_subtotal_non_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    sale_id: Mapped[int] = mapped_column(
        ForeignKey("sales.id", ondelete="CASCADE"), index=True
    )
    # Si el producto se elimina, queda vacío; la venta conserva su copia de datos
    product_id: Mapped[int | None] = mapped_column(
        ForeignKey("products.id", ondelete="SET NULL"), index=True
    )
    product_name: Mapped[str] = mapped_column(String(150))
    product_sku: Mapped[str] = mapped_column(String(50))
    quantity: Mapped[int]
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    subtotal: Mapped[Decimal] = mapped_column(Numeric(14, 2))

    sale: Mapped[Sale] = relationship(back_populates="items")


class SalePayment(Base):
    __tablename__ = "sale_payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_sale_payments_amount_positive"),
        CheckConstraint("exchange_rate > 0", name="ck_sale_payments_rate_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    sale_id: Mapped[int] = mapped_column(
        ForeignKey("sales.id", ondelete="CASCADE"), index=True
    )
    method: Mapped[PaymentMethod] = mapped_column(
        Enum(PaymentMethod, name="payment_method")
    )
    # Moneda en la que pagó el cliente y monto en esa moneda
    currency: Mapped[PaymentCurrency] = mapped_column(
        Enum(PaymentCurrency, name="payment_currency")
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    exchange_rate: Mapped[Decimal] = mapped_column(Numeric(20, 8))  # Bs por 1 unidad (1 si es Bs)
    amount_bs: Mapped[Decimal] = mapped_column(Numeric(18, 2))

    sale: Mapped[Sale] = relationship(back_populates="payments")


class SaleStatusHistory(Base):
    __tablename__ = "sale_status_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    sale_id: Mapped[int] = mapped_column(
        ForeignKey("sales.id", ondelete="CASCADE"), index=True
    )
    # El tipo "sale_status" lo crea la tabla sales; aquí solo se reutiliza
    previous_status: Mapped[SaleStatus | None] = mapped_column(
        ENUM(SaleStatus, name="sale_status", create_type=False)
    )
    new_status: Mapped[SaleStatus] = mapped_column(
        ENUM(SaleStatus, name="sale_status", create_type=False)
    )
    changed_by_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    note: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    sale: Mapped[Sale] = relationship(back_populates="history")
    changed_by: Mapped[User] = relationship()

    @property
    def changed_by_name(self) -> str:
        return self.changed_by.username