"""Card read-only endpoints (masked card references only)."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.permissions import require_analyst_or_admin
from app.db.session import get_db
from app.models.card import Card
from app.models.user import User
from app.schemas.card import CardOut
from app.schemas.common import PaginatedResponse

router = APIRouter(prefix="/cards", tags=["Cards"])
settings = get_settings()


@router.get("", response_model=PaginatedResponse[CardOut])
def list_cards(
    limit: int = Query(default=settings.default_page_size, ge=1, le=settings.max_page_size),
    offset: int = Query(default=0, ge=0),
    account_id: uuid.UUID | None = Query(default=None),
    card_status: str | None = Query(default=None),
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> PaginatedResponse[CardOut]:
    """Return paginated payment cards with optional account and status filters."""
    conditions = []
    if account_id is not None:
        conditions.append(Card.account_id == account_id)
    if card_status is not None:
        conditions.append(Card.card_status == card_status)

    count_stmt = select(func.count()).select_from(Card)
    data_stmt = select(Card)
    if conditions:
        count_stmt = count_stmt.where(*conditions)
        data_stmt = data_stmt.where(*conditions)

    total = db.scalar(count_stmt) or 0
    items = list(
        db.scalars(
            data_stmt.order_by(Card.created_at.asc(), Card.id.asc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{card_id}", response_model=CardOut)
def get_card(
    card_id: uuid.UUID,
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> Card:
    """Return a single payment card by UUID."""
    card = db.get(Card, card_id)
    if card is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Card not found",
        )
    return card
