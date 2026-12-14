from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, Numeric, func, text
from sqlalchemy.dialects.postgresql import ENUM
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.enums import Currency


class ConfigInventory(Base):
    """Configuración global del inventario. Siempre hay una sola fila (id = 1)."""

    __tablename__ = "config_inventory"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_config_inventory_single_row"),
        CheckConstraint(
            "default_min_stock >= 0", name="ck_config_inventory_min_stock_non_negative"
        ),
        CheckConstraint(
            "tax_rate >= 0 AND tax_rate <= 100", name="ck_config_inventory_tax_rate_range"
        ),
        CheckConstraint(
            "discount_percent >= 0 AND discount_percent <= 100",
            name="ck_config_inventory_discount_range",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False, default=1)
    default_min_stock: Mapped[int] = mapped_column(default=5)
    # El tipo "currency" ya existe en PostgreSQL (lo creó exchange_rates).
    # create_type=False evita que intente crearlo una segunda vez.
    preferred_currency: Mapped[Currency] = mapped_column(
        ENUM(Currency, name="currency", create_type=False), default=Currency.USD
    )
    # IVA en porcentaje: 16.00 significa 16 %
    tax_rate: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("16.00"), server_default=text("16.00")
    )
    # Descuentos: el ADMIN los activa y define el porcentaje
    discount_enabled: Mapped[bool] = mapped_column(
        default=False, server_default=text("false")
    )
    discount_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("0.00"), server_default=text("0")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )