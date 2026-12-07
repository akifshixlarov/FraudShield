"""User and Analyst management service."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.security import hash_password
from app.models.analyst import Analyst
from app.models.user import User, UserRole
from app.schemas.user import UserCreate


def list_users(db: Session, limit: int, offset: int) -> tuple[list[User], int]:
    """Return paginated users with optional analyst profiles."""
    total = db.scalar(select(func.count()).select_from(User)) or 0
    stmt = (
        select(User)
        .options(joinedload(User.analyst_profile))
        .order_by(User.created_at.asc(), User.id.asc())
        .limit(limit)
        .offset(offset)
    )
    items = list(db.scalars(stmt).unique().all())
    return items, total


def create_user(db: Session, payload: UserCreate) -> User:
    """Create a new user and optional analyst profile."""
    user = User(
        username=payload.username,
        email=str(payload.email),
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=payload.is_active,
    )
    db.add(user)
    db.flush()

    if payload.role == UserRole.ANALYST or payload.employee_code:
        analyst = Analyst(
            user_id=user.id,
            employee_code=payload.employee_code or f"EMP-{str(user.id)[:8].upper()}",
            display_name=payload.display_name or payload.username,
            department=payload.department or "Cyberfraud Operations",
        )
        db.add(analyst)

    db.commit()
    db.refresh(user)
    return user
