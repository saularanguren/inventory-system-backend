from pydantic import BaseModel, ConfigDict, EmailStr, Field
from app.models import Role

class UserOut(BaseModel):
    id: int
    username: str
    email: EmailStr
    role: Role
    is_active: bool

    model_config = ConfigDict(from_attributes=True)

class UserCreate(BaseModel):
    username: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=20)

class UserStatusUpdate(BaseModel):
    is_active: bool