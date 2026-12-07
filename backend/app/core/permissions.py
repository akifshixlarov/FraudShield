"""Centralized Role-Based Access Control (RBAC) dependencies."""

from collections.abc import Callable

from fastapi import Depends, HTTPException, status

from app.core.dependencies import get_current_active_user
from app.models.user import User, UserRole


def require_roles(*allowed_roles: UserRole) -> Callable[[User], User]:
    """Build a FastAPI dependency that enforces one of the allowed UserRoles."""

    def _role_checker(current_user: User = Depends(get_current_active_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this operation",
            )
        return current_user

    return _role_checker


require_admin = require_roles(UserRole.ADMIN)
require_analyst_or_admin = require_roles(UserRole.ADMIN, UserRole.ANALYST)
