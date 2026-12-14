"""payments with currency and new methods

Revision ID: 5399e9614b66
Revises: 1d096855c98e
Create Date: 2026-12-13 12:19:25.995824

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '5399e9614b66'
down_revision: Union[str, Sequence[str], None] = '1d096855c98e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1) Métodos de pago nuevos
    for value in ("PUNTO", "ZELLE", "PAYPAL", "BINANCE"):
        op.execute(f"ALTER TYPE payment_method ADD VALUE IF NOT EXISTS '{value}'")

    # 2) Tipo con las monedas de pago (incluye el bolívar)
    postgresql.ENUM("USD", "EUR", "USDT", "BS", name="payment_currency").create(
        op.get_bind(), checkfirst=True
    )

    # 3) Columnas nuevas; primero vacías para poder rellenar los pagos existentes
    op.add_column(
        "sale_payments",
        sa.Column(
            "currency",
            postgresql.ENUM(
                "USD", "EUR", "USDT", "BS", name="payment_currency", create_type=False
            ),
            nullable=True,
        ),
    )
    op.add_column(
        "sale_payments", sa.Column("exchange_rate", sa.Numeric(20, 8), nullable=True)
    )

    # Los pagos antiguos estaban en la moneda de su venta, con la tasa de su venta
    op.execute(
        """
        UPDATE sale_payments AS p
        SET currency = s.currency::text::payment_currency,
            exchange_rate = s.exchange_rate
        FROM sales AS s
        WHERE s.id = p.sale_id
        """
    )

    op.alter_column("sale_payments", "currency", nullable=False)
    op.alter_column("sale_payments", "exchange_rate", nullable=False)
    op.create_check_constraint(
        "ck_sale_payments_rate_positive", "sale_payments", "exchange_rate > 0"
    )


def downgrade() -> None:
    op.drop_constraint("ck_sale_payments_rate_positive", "sale_payments", type_="check")
    op.drop_column("sale_payments", "exchange_rate")
    op.drop_column("sale_payments", "currency")
    postgresql.ENUM(name="payment_currency").drop(op.get_bind(), checkfirst=True)
    # PostgreSQL no permite quitar valores de un enum: los métodos nuevos se quedan