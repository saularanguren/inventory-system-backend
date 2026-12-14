from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import joinedload
from sqlalchemy.exc import IntegrityError

from app.dependencies import CurrentUser, DbSession, get_current_admin
from app.models import Category, Product, Role
from app.schemas.product import ProductCreate, ProductList, ProductOut, ProductUpdate
from app.services.inventory_config import get_config
from app.services.products import get_pricing, to_product_out

router = APIRouter(prefix="/products", tags=["Products"])

def _get_or_404(db: DbSession, product_id: int) -> Product:
    product = db.scalar(
        select(Product)
        .options(joinedload(Product.category))
        .where(Product.id == product_id)
    )
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Producto no encontrado"
        )
    return product

def _ensure_active_category(db: DbSession, category_id: int) -> None:
    category = db.get(Category, category_id)
    if category is None or not category.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La categoría no existe o está inactiva",
        )


@router.get("", response_model=ProductList)
def list_products(
    db: DbSession,
    current_user: CurrentUser,
    q: str | None = None,
    category_id: int | None = None,
    include_inactive: bool = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    filters = []
    if q:
        filters.append(
            or_(
                Product.name.icontains(q, autoescape=True),
                Product.sku.icontains(q, autoescape=True),
            )
        )
    if category_id is not None:
        filters.append(Product.category_id == category_id)
    # Solo el ADMIN puede ver los productos desactivados
    if not (include_inactive and current_user.role == Role.ADMIN):
        filters.append(Product.is_active.is_(True))

    total = db.scalar(select(func.count()).select_from(Product).where(*filters))

    products = db.scalars(
        select(Product)
        .options(joinedload(Product.category))
        .where(*filters)
        .order_by(Product.name, Product.id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).all()

    currency, rate = get_pricing(db)
    return ProductList(
        items=[to_product_out(p, currency, rate) for p in products],
        total=total,
        page=page,
        page_size=page_size,
        currency=currency,
        rate=rate.rate if rate else None,
        rate_fetched_at=rate.fetched_at if rate else None,
    )


@router.get("/{product_id}", response_model=ProductOut)
def read_product(product_id: int, db: DbSession, current_user: CurrentUser):
    product = _get_or_404(db, product_id)
    if not product.is_active and current_user.role != Role.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Producto no encontrado"
        )
    currency, rate = get_pricing(db)
    return to_product_out(product, currency, rate)


@router.post(
    "",
    response_model=ProductOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_admin)],
)
def create_product(data: ProductCreate, db: DbSession):
    _ensure_active_category(db, data.category_id)

    min_stock = data.min_stock
    if min_stock is None:
        min_stock = get_config(db).default_min_stock

    product = Product(
        name=data.name,
        description=data.description,
        category_id=data.category_id,
        price=data.price,
        stock_quantity=data.stock_quantity,
        min_stock=min_stock,
    )
    db.add(product)
    db.commit()
    db.refresh(product)

    currency, rate = get_pricing(db)
    return to_product_out(product, currency, rate)


@router.patch(
    "/{product_id}",
    response_model=ProductOut,
    dependencies=[Depends(get_current_admin)],
)
def update_product(product_id: int, data: ProductUpdate, db: DbSession):
    product = _get_or_404(db, product_id)
    changes = data.model_dump(exclude_unset=True)

    if "category_id" in changes and changes["category_id"] != product.category_id:
        _ensure_active_category(db, changes["category_id"])

    for field, value in changes.items():
        setattr(product, field, value)

    db.commit()
    db.refresh(product)

    currency, rate = get_pricing(db)
    return to_product_out(product, currency, rate)

# TODO: EN MODULO DE VENTAS HAY QUE REVISAR EL HECHO DE ELIMINAR PRODUCTOS
@router.delete(
    "/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(get_current_admin)],
)
def delete_product(product_id: int, db: DbSession):
    product = _get_or_404(db, product_id)

    db.delete(product)
    try:
        db.commit()
    except IntegrityError:
        # Más adelante, un producto con ventas no se podrá borrar
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "No se puede eliminar: otros registros dependen de este producto. "
                "Puedes desactivarlo en su lugar."
            ),
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)