"""Authentication endpoints: login, current user, and stateless logout."""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_active_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import LogoutResponse, TokenResponse
from app.schemas.user import UserOut
from app.services.auth_service import authenticate_user, issue_user_token

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate user with OAuth2 password flow and return a signed JWT access token."""
    user = authenticate_user(db, form_data.username, form_data.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive",
        )

    token, expires_in = issue_user_token(user)
    return TokenResponse(access_token=token, token_type="bearer", expires_in=expires_in)


@router.get("/me", response_model=UserOut)
def read_current_user(current_user: User = Depends(get_current_active_user)) -> User:
    """Return the currently authenticated active user profile."""
    return current_user


@router.post("/logout", response_model=LogoutResponse)
def logout(current_user: User = Depends(get_current_active_user)) -> LogoutResponse:
    """Stateless JWT logout endpoint.

    Note: Phase 1 uses stateless JWT access tokens without a server-side revocation
    store. Clients must discard the token locally; server-side token revocation
    (e.g., Redis denylist) is deferred to a later phase.
    """
    return LogoutResponse(
        message=f"Logout acknowledged for user '{current_user.username}'. Discard the bearer token on the client.",
        strategy="stateless_client_discard",
    )
