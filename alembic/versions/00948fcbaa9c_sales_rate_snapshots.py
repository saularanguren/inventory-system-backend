"""sales rate snapshots

Revision ID: 00948fcbaa9c
Revises: 09b64b6bff70
Create Date: 2026-12-15 12:30:08.322906

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '00948fcbaa9c'
down_revision: Union[str, Sequence[str], None] = '09b64b6bff70'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for column in ("rate_usd", "rate_eur", "rate_usdt"):
        op.add_column("sales", sa.Column(column, sa.Numeric(20, 8), nullable=True))

    # Ventas anteriores: para su propia moneda, la tasa que ya guardaban; para las
    # demás, la última tasa del historial anterior a la venta (o la más antigua)
    for code, column in (("USD", "rate_usd"), ("EUR", "rate_eur"), ("USDT", "rate_usdt")):
        op.execute(
            f"""
            UPDATE sales AS s
            SET {column} = CASE
                WHEN s.currency = '{code}' THEN s.exchange_rate
                ELSE COALESCE(
                    (SELECT r.rate FROM exchange_rates AS r
                     WHERE r.currency = '{code}' AND r.fetched_at <= s.created_at
                     ORDER BY r.fetched_at DESC LIMIT 1),
                    (SELECT r.rate FROM exchange_rates AS r
                     WHERE r.currency = '{code}'
                     ORDER BY r.fetched_at ASC LIMIT 1)
                )
            END
            """
        )


def downgrade() -> None:
    for column in ("rate_usdt", "rate_eur", "rate_usd"):
        op.drop_column("sales", column)
