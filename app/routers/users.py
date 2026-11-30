from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.dependencies import DbSession, get_current_admin
from app.models import Role, User
from app.schemas.user import UserCreate, UserOut, UserStatusUpdate
from app.security import hash_password

router = APIRouter(
    prefix="/users",
    tags=["Users"],
    dependencies=[Depends(get_current_admin)],
)

@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_employee(data: UserCreate, db: DbSession):
    email = data.email.lower()

    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe un usuario con ese correo",
        )

    user = User(
        username=data.username,
        email=email,
        hashed_password=hash_password(data.password),
        role=Role.EMPLOYEE,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user

@router.get("", response_model=list[UserOut])
def list_users(db: DbSession):
    return db.scalars(select(User).order_by(User.id)).all()

@router.patch("/{user_id}/status", response_model=UserOut)
def set_user_status(user_id: int, data: UserStatusUpdate, db: DbSession):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado"
        )
    if user.role == Role.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se puede desactivar al ADMIN",
        )

    user.is_active = data.is_active
    db.commit()
    db.refresh(user)
    return user