from sqlalchemy.orm import Session

from app.models import Currency, ExchangeRate, Product
from app.schemas.product import ProductOut
from app.services.exchange_rates import get_latest_rate, to_bs
from app.services.inventory_config import get_config

def get_pricing(db: Session) -> tuple[Currency, ExchangeRate | None]:
    """Moneda en que están los precios y su tasa más reciente (None si aún no hay)."""
    currency = get_config(db).preferred_currency
    return currency, get_latest_rate(db, currency)

def to_product_out(
    product: Product, currency: Currency, rate: ExchangeRate | None
) -> ProductOut:
    return ProductOut(
        id=product.id,
        sku=product.sku,
        name=product.name,
        description=product.description,
        category_id=product.category_id,
        category_name=product.category.name,
        price=product.price,
        price_currency=currency,
        price_bs=to_bs(product.price, rate.rate) if rate else None,
        stock_quantity=product.stock_quantity,
        min_stock=product.min_stock,
        is_active=product.is_active,
        created_at=product.created_at,
        updated_at=product.updated_at,
    )