"""Phase 2 deterministic detection evaluation and rule inspection endpoints."""

from __future__ import annotations

import uuid
from collections.abc import Callable

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.permissions import require_analyst_or_admin
from app.db.session import get_db
from app.detection.base import InvalidRuleConfigError, RuleEvaluationResult
from app.detection.engine import (
    DetectionService,
    ResourceNotFoundError,
    UnsupportedRuleTargetError,
)
from app.models.fraud_rule import FraudRule
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.detection import (
    CustomerSecurityEvaluateRequest,
    CustomerTransactionsEvaluateRequest,
    DetectionEvaluationResponse,
    SingleRuleEvaluateRequest,
    TransactionEvaluateRequest,
)
from app.schemas.fraud_rule import FraudRuleOut

router = APIRouter(prefix="/detection", tags=["Detection"])
settings = get_settings()
detection_service = DetectionService()


def _to_evaluation_response(
    results: list[RuleEvaluationResult],
) -> DetectionEvaluationResponse:
    matched_count = sum(1 for item in results if item.matched)
    return DetectionEvaluationResponse(
        evaluated_count=len(results),
        matched_count=matched_count,
        results=results,
    )


def _execute_evaluation(
    evaluator: Callable[[], list[RuleEvaluationResult]],
) -> DetectionEvaluationResponse:
    try:
        results = evaluator()
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (InvalidRuleConfigError, UnsupportedRuleTargetError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    return _to_evaluation_response(results)


@router.post("/transactions/{transaction_id}/evaluate", response_model=DetectionEvaluationResponse)
def evaluate_transaction(
    transaction_id: uuid.UUID,
    rule_codes: list[str] | None = Query(default=None),
    payload: TransactionEvaluateRequest | None = Body(default=None),
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> DetectionEvaluationResponse:
    """Evaluate transaction detection rules against a single transaction."""
    selected_codes = rule_codes if rule_codes is not None else (
        payload.rule_codes if payload is not None else None
    )
    return _execute_evaluation(
        lambda: detection_service.evaluate_transaction(
            db,
            transaction_id=transaction_id,
            rule_codes=selected_codes,
        )
    )


@router.post(
    "/customers/{customer_id}/transactions/evaluate",
    response_model=DetectionEvaluationResponse,
)
def evaluate_customer_transactions(
    customer_id: uuid.UUID,
    payload: CustomerTransactionsEvaluateRequest | None = Body(default=None),
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> DetectionEvaluationResponse:
    """Evaluate transaction detection rules across a customer's recent transactions."""
    request = payload or CustomerTransactionsEvaluateRequest()
    return _execute_evaluation(
        lambda: detection_service.evaluate_customer_transactions(
            db,
            customer_id=customer_id,
            limit=request.limit,
            rule_codes=request.rule_codes,
        )
    )


@router.post(
    "/customers/{customer_id}/account-security/evaluate",
    response_model=DetectionEvaluationResponse,
)
def evaluate_customer_account_security(
    customer_id: uuid.UUID,
    payload: CustomerSecurityEvaluateRequest | None = Body(default=None),
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> DetectionEvaluationResponse:
    """Evaluate Account Takeover detection rules for a customer."""
    request = payload or CustomerSecurityEvaluateRequest()
    return _execute_evaluation(
        lambda: detection_service.evaluate_customer_security(
            db,
            customer_id=customer_id,
            login_event_id=request.login_event_id,
            rule_codes=request.rule_codes,
        )
    )


@router.get("/rules", response_model=PaginatedResponse[FraudRuleOut])
def list_detection_rules(
    limit: int = Query(default=settings.default_page_size, ge=1, le=settings.max_page_size),
    offset: int = Query(default=0, ge=0),
    rule_category: str | None = Query(default=None),
    is_enabled: bool | None = Query(default=None),
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> PaginatedResponse[FraudRuleOut]:
    """Return paginated fraud rule configurations with optional category and enabled filters."""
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


@router.get("/rules/{rule_code}", response_model=FraudRuleOut)
def get_detection_rule_by_code(
    rule_code: str,
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> FraudRule:
    """Return a single fraud rule configuration by rule_code."""
    rule = db.scalar(select(FraudRule).where(FraudRule.rule_code == rule_code))
    if rule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Fraud rule '{rule_code}' not found",
        )
    return rule


@router.post("/rules/{rule_code}/evaluate", response_model=DetectionEvaluationResponse)
def evaluate_single_rule(
    rule_code: str,
    payload: SingleRuleEvaluateRequest,
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> DetectionEvaluationResponse:
    """Evaluate a single registered detection rule against a customer target."""
    return _execute_evaluation(
        lambda: [
            detection_service.evaluate_single_rule(
                db,
                rule_code=rule_code,
                customer_id=payload.customer_id,
                transaction_id=payload.transaction_id,
                login_event_id=payload.login_event_id,
            )
        ]
    )
