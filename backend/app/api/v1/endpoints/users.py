"""Admin-only user and analyst account management endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.permissions import require_admin
from app.db.session import get_db
from app.models.analyst import Analyst
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.user import UserCreate, UserOut
from app.services.user_service import create_user, list_users

router = APIRouter(prefix="/users", tags=["Users (Admin)"])
settings = get_settings()


@router.get("", response_model=PaginatedResponse[UserOut])
def get_users(
    limit: int = Query(default=20, ge=1, le=settings.max_page_size),
    offset: int = Query(default=0, ge=0),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PaginatedResponse[UserOut]:
    """List application users and analyst profiles (ADMIN only)."""
    items, total = list_users(db, limit=limit, offset=offset)
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_new_user(
    payload: UserCreate,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> User:
    """Create a new analyst or admin user account (ADMIN only)."""
    existing = db.scalar(
        select(User).where(or_(User.username == payload.username, User.email == str(payload.email)))
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email already exists",
        )
    if payload.employee_code:
        existing_emp = db.scalar(
            select(Analyst).where(Analyst.employee_code == payload.employee_code)
        )
        if existing_emp is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Employee code already exists",
            )
    return create_user(db, payload)
