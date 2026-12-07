"""Authentication service."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, verify_password
from app.models.user import User


def authenticate_user(db: Session, username: str, password: str) -> User | None:
    """Verify username and password; return User if valid, else None."""
    stmt = select(User).where(User.username == username)
    user = db.scalar(stmt)
    if user is None:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


def issue_user_token(user: User) -> tuple[str, int]:
    """Issue a signed JWT access token for an authenticated user."""
    return create_access_token(subject=str(user.id), role=user.role.value)
