"""generated codes that never truncate

Revision ID: 09b64b6bff70
Revises: 5399e9614b66
Create Date: 2026-12-13 12:33:27.027043

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '09b64b6bff70'
down_revision: Union[str, Sequence[str], None] = '5399e9614b66'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


NEW_SKU = "'PRD-' || lpad(CAST(id AS text), GREATEST(6, length(CAST(id AS text))), '0')"
NEW_CODE = "'VTA-' || lpad(CAST(id AS text), GREATEST(6, length(CAST(id AS text))), '0')"
OLD_SKU = "'PRD-' || lpad(CAST(id AS text), 6, '0')"
OLD_CODE = "'VTA-' || lpad(CAST(id AS text), 6, '0')"


def _recreate(table: str, column: str, size: int, expression: str, index: str) -> None:
    op.drop_column(table, column)  # al borrarla, PostgreSQL borra también su índice
    op.add_column(
        table,
        sa.Column(
            column, sa.String(size), sa.Computed(expression, persisted=True), nullable=False
        ),
    )
    op.create_index(index, table, [column], unique=True)


def upgrade() -> None:
    _recreate("products", "sku", 50, NEW_SKU, "ix_products_sku")
    _recreate("sales", "code", 20, NEW_CODE, "ix_sales_code")


def downgrade() -> None:
    _recreate("products", "sku", 50, OLD_SKU, "ix_products_sku")
    _recreate("sales", "code", 20, OLD_CODE, "ix_sales_code")