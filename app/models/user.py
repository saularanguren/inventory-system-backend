import enum
from datetime import datetime
from sqlalchemy import DateTime, Enum, String, func, Index, text
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base

class Role(enum.StrEnum):
    ADMIN = "ADMIN"
    EMPLOYEE = "EMPLOYEE"

class User(Base):
    __tablename__ = "users"

    """ Únicamente puede existir un solo ADMIN. Validarlo solo en el código es frágil, 
        así que PostgreSQL se encarga de impedirlo, con un índice único parcial: único 
        solo para las filas cuyo rol es ADMIN. """

    __table_args__ = (
        Index(
            "uq_single_admin",
            "role",
            unique=True,
            postgresql_where=text("role = 'ADMIN'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(Enum(Role, name="user_role"), default=Role.EMPLOYEE)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )