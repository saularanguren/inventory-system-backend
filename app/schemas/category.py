from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

# Texto sin espacios sobrantes en los extremos, de 2 a 100 caracteres
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)
]

class CategoryCreate(BaseModel):
    name: Name
    description: str | None = Field(default=None, max_length=255)

class CategoryUpdate(BaseModel):
    name: Name | None = None
    description: str | None = Field(default=None, max_length=255)
    is_active: bool | None = None

    @field_validator("name", "is_active")
    @classmethod
    def not_null(cls, value):
        # Estos campos pueden omitirse, pero no enviarse como null
        if value is None:
            raise ValueError("No puede ser null")
        return value

class CategoryOut(BaseModel):
    id: int
    name: str
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)