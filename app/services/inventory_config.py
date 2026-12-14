from sqlalchemy.orm import Session

from app.models import ConfigInventory, Currency
from app.schemas.inventory_config import InventoryConfigUpdate


def get_config(db: Session) -> ConfigInventory:
    """Devuelve la configuración; si aún no existe, la crea con los valores por defecto."""
    config = db.get(ConfigInventory, 1)
    if config is None:
        config = ConfigInventory(
            id=1, default_min_stock=5, preferred_currency=Currency.USD
        )
        db.add(config)
        db.commit()
        db.refresh(config)
    return config


def update_config(db: Session, data: InventoryConfigUpdate) -> ConfigInventory:
    config = get_config(db)
    config.default_min_stock = data.default_min_stock
    config.preferred_currency = data.preferred_currency
    config.tax_rate = data.tax_rate
    config.discount_enabled = data.discount_enabled
    config.discount_percent = data.discount_percent
    db.commit()
    db.refresh(config)
    return config