"""User and Analyst Pydantic schemas (never expose password_hash)."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.user import UserRole


class AnalystOut(BaseModel):
    """Analyst profile output schema."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    employee_code: str
    display_name: str
    department: str
    created_at: datetime


class UserOut(BaseModel):
    """Authenticated user output schema (password_hash excluded)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    username: str
    email: EmailStr
    role: UserRole
    is_active: bool
    created_at: datetime
    updated_at: datetime
    analyst_profile: AnalystOut | None = None


class UserCreate(BaseModel):
    """Admin-only schema to create a new user/analyst account."""

    username: str = Field(min_length=3, max_length=64)
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    role: UserRole = UserRole.ANALYST
    is_active: bool = True
    employee_code: str | None = Field(default=None, max_length=32)
    display_name: str | None = Field(default=None, max_length=120)
    department: str | None = Field(default=None, max_length=120)
