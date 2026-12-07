"""Fraud rule metadata management endpoints (Phase 1 configuration only)."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.permissions import require_admin, require_analyst_or_admin
from app.db.session import get_db
from app.detection.base import InvalidRuleConfigError
from app.detection.registry import RULE_REGISTRY, validate_rule_parameters
from app.models.fraud_rule import FraudRule
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.fraud_rule import FraudRuleCreate, FraudRuleOut, FraudRuleUpdate

router = APIRouter(prefix="/fraud-rules", tags=["Fraud Rules"])
settings = get_settings()


def _validate_registered_parameters(rule_code: str, parameters: dict[str, Any] | None) -> None:
    """Validate rule parameters against the detection registry when rule_code is registered."""
    if rule_code not in RULE_REGISTRY:
        return
    try:
        validate_rule_parameters(rule_code, parameters)
    except InvalidRuleConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.get("", response_model=PaginatedResponse[FraudRuleOut])
def list_fraud_rules(
    limit: int = Query(default=settings.default_page_size, ge=1, le=settings.max_page_size),
    offset: int = Query(default=0, ge=0),
    rule_category: str | None = Query(default=None),
    is_enabled: bool | None = Query(default=None),
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> PaginatedResponse[FraudRuleOut]:
    """Return paginated fraud rule metadata with optional category and enabled filters."""
    conditions = []
    if rule_category is not None:
        conditions.append(FraudRule.rule_category == rule_category)
    if is_enabled is not None:
        conditions.append(FraudRule.is_enabled == is_enabled)

    count_stmt = select(func.count()).select_from(FraudRule)
    data_stmt = select(FraudRule)
    if conditions:
        count_stmt = count_stmt.where(*conditions)
        data_stmt = data_stmt.where(*conditions)

    total = db.scalar(count_stmt) or 0
    items = list(
        db.scalars(
            data_stmt.order_by(FraudRule.rule_code.asc(), FraudRule.id.asc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{rule_id}", response_model=FraudRuleOut)
def get_fraud_rule(
    rule_id: uuid.UUID,
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> FraudRule:
    """Return a single fraud rule by UUID."""
    rule = db.get(FraudRule, rule_id)
    if rule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Fraud rule not found",
        )
    return rule


@router.post("", response_model=FraudRuleOut, status_code=status.HTTP_201_CREATED)
def create_fraud_rule(
    payload: FraudRuleCreate,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> FraudRule:
    """Create a new fraud rule metadata record (ADMIN only)."""
    existing = db.scalar(select(FraudRule).where(FraudRule.rule_code == payload.rule_code))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Fraud rule with code '{payload.rule_code}' already exists",
        )

    _validate_registered_parameters(payload.rule_code, payload.parameters)

    rule = FraudRule(**payload.model_dump())
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


@router.patch("/{rule_id}", response_model=FraudRuleOut)
def update_fraud_rule(
    rule_id: uuid.UUID,
    payload: FraudRuleUpdate,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> FraudRule:
    """Update mutable fraud rule metadata fields (ADMIN only)."""
    rule = db.get(FraudRule, rule_id)
    if rule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Fraud rule not found",
        )

    updates = payload.model_dump(exclude_unset=True)
    if "parameters" in updates:
        if updates["parameters"] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Parameter 'parameters' cannot be null",
            )
        _validate_registered_parameters(rule.rule_code, updates["parameters"])

    for field, value in updates.items():
        setattr(rule, field, value)

    db.commit()
    db.refresh(rule)
    return rule
