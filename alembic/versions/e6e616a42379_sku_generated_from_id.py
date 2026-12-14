"""sku generated from id

Revision ID: e6e616a42379
Revises: c2a0f0103611
Create Date: 2026-12-01 20:01:42.678327

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e6e616a42379'
down_revision: Union[str, Sequence[str], None] = 'c2a0f0103611'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Al borrar la columna, PostgreSQL borra también su índice
    op.drop_column("products", "sku")
    op.add_column(
        "products",
        sa.Column(
            "sku",
            sa.String(length=50),
            sa.Computed("'PRD-' || lpad(CAST(id AS text), 6, '0')", persisted=True),
            nullable=False,
        ),
    )
    op.create_index("ix_products_sku", "products", ["sku"], unique=True)


def downgrade() -> None:
    op.drop_column("products", "sku")
    op.add_column("products", sa.Column("sku", sa.String(length=50), nullable=True))
    op.execute("UPDATE products SET sku = 'PRD-' || lpad(CAST(id AS text), 6, '0')")
    op.alter_column("products", "sku", nullable=False)
    op.create_index("ix_products_sku", "products", ["sku"], unique=True)