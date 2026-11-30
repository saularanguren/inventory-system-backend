from sqlalchemy import select
from app.config import settings
from app.database import SessionLocal
from app.models import Role, User
from app.security import hash_password

def create_default_admin() -> None:
    with SessionLocal() as db:
        existing = db.scalar(select(User).where(User.role == Role.ADMIN))

        if existing:
            print("El ADMIN ya existe, no se hace nada.")
            return

        admin = User(
            username=settings.admin_username,
            email=settings.admin_email,
            hashed_password=hash_password(settings.admin_password),
            role=Role.ADMIN,
        )

        db.add(admin)
        db.commit()
        print(f"ADMIN creado: {admin.email}")

if __name__ == "__main__":
    create_default_admin()