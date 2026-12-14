from fastapi import APIRouter, Depends

from app.dependencies import DbSession, get_current_admin, get_current_user
from app.schemas.inventory_config import InventoryConfigOut, InventoryConfigUpdate
from app.services.inventory_config import get_config, update_config

router = APIRouter(prefix="/config/inventory", tags=["Config"])

@router.get(
    "", response_model=InventoryConfigOut, dependencies=[Depends(get_current_user)]
)
def read_inventory_config(db: DbSession):
    return get_config(db)

@router.put(
    "", response_model=InventoryConfigOut, dependencies=[Depends(get_current_admin)]
)
def update_inventory_config(data: InventoryConfigUpdate, db: DbSession):
    return update_config(db, data)