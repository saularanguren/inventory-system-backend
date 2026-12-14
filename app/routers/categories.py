from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.dependencies import CurrentUser, DbSession, get_current_admin
from app.models import Category, Role, Product
from app.schemas.category import CategoryCreate, CategoryOut, CategoryUpdate

router = APIRouter(prefix="/categories", tags=["Categories"])

def _get_or_404(db: DbSession, category_id: int) -> Category:
    category = db.get(Category, category_id)
    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Categoría no encontrada"
        )
    return category

def _name_taken(db: DbSession, name: str, exclude_id: int | None = None) -> bool:
    """¿Ya existe una categoría con ese nombre, sin distinguir mayúsculas?"""
    stmt = select(Category.id).where(func.lower(Category.name) == func.lower(name))
    if exclude_id is not None:
        stmt = stmt.where(Category.id != exclude_id)
    return db.scalar(stmt) is not None


@router.get("", response_model=list[CategoryOut])
def list_categories(
    db: DbSession,
    current_user: CurrentUser,
    q: str | None = None,
    include_inactive: bool = False,
):
    stmt = select(Category).order_by(Category.name)

    if q:
        stmt = stmt.where(Category.name.icontains(q, autoescape=True))

    # Solo el ADMIN puede ver las categorías desactivadas
    if not (include_inactive and current_user.role == Role.ADMIN):
        stmt = stmt.where(Category.is_active.is_(True))

    return db.scalars(stmt).all()


@router.get("/{category_id}", response_model=CategoryOut)
def read_category(category_id: int, db: DbSession, current_user: CurrentUser):
    category = _get_or_404(db, category_id)
    if not category.is_active and current_user.role != Role.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Categoría no encontrada"
        )
    return category


@router.post(
    "",
    response_model=CategoryOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_admin)],
)
def create_category(data: CategoryCreate, db: DbSession):
    if _name_taken(db, data.name):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una categoría con ese nombre",
        )

    category = Category(name=data.name, description=data.description)
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


@router.patch(
    "/{category_id}",
    response_model=CategoryOut,
    dependencies=[Depends(get_current_admin)],
)
def update_category(category_id: int, data: CategoryUpdate, db: DbSession):
    category = _get_or_404(db, category_id)

    # Solo los campos que el cliente envió (los omitidos no se tocan)
    changes = data.model_dump(exclude_unset=True)

    new_name = changes.get("name")
    if new_name is not None and _name_taken(db, new_name, exclude_id=category_id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una categoría con ese nombre",
        )

    for field, value in changes.items():
        setattr(category, field, value)

    db.commit()
    db.refresh(category)
    return category


@router.delete(
    "/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(get_current_admin)],
)
def delete_category(category_id: int, db: DbSession):
    category = _get_or_404(db, category_id)

    # Productos que usan esta categoría (activos e inactivos)
    product_count = db.scalar(
        select(func.count()).select_from(Product).where(Product.category_id == category_id)
    )
    if product_count:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"No se puede eliminar: la categoría tiene {product_count} "
                "producto(s) asociado(s). Elimínalos, muévelos a otra categoría "
                "o desactiva la categoría."
            ),
        )

    db.delete(category)
    try:
        db.commit()
    except IntegrityError:
        # Respaldo: la base de datos también lo impide (por ejemplo, si alguien
        # creó un producto en esa categoría justo en este instante)
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se puede eliminar: la categoría tiene productos asociados",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)