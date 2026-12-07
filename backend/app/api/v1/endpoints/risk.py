"""Phase 3 customer risk scoring, evaluation, and configuration endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.alerts.service import AlertService
from app.core.permissions import require_admin, require_analyst_or_admin
from app.correlation.engine import EventCorrelationEngine
from app.db.session import get_db
from app.detection.base import InvalidRuleConfigError
from app.detection.engine import (
    DetectionService,
    ResourceNotFoundError,
    UnsupportedRuleTargetError,
)
from app.models.correlation_result import CorrelationResult
from app.models.fraud_rule import FraudRule
from app.models.risk_assessment import RiskAssessment
from app.models.user import User
from app.risk_scoring import (
    RiskScoringConfigData,
    RiskScoringEngine,
    load_scoring_config,
    save_scoring_config,
)
from app.schemas.alert import AlertOut
from app.schemas.risk import (
    RiskAssessmentOut,
    RiskEvaluateRequest,
    RiskEvaluateResponse,
)

router = APIRouter(prefix="/risk", tags=["Risk Scoring"])

detection_service = DetectionService()
correlation_engine = EventCorrelationEngine()
risk_engine = RiskScoringEngine()
alert_service = AlertService()


@router.post("/customers/{customer_id}/evaluate", response_model=RiskEvaluateResponse)
def evaluate_customer_risk(
    customer_id: uuid.UUID,
    payload: RiskEvaluateRequest | None = Body(default=None),
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> RiskEvaluateResponse:
    """Run detection, correlation, risk scoring, and alert deduplication for a customer."""
    request = payload or RiskEvaluateRequest()

    try:
        tx_results = detection_service.evaluate_customer_transactions(
            db,
            customer_id=customer_id,
            limit=request.transaction_limit,
        )
        ato_results = detection_service.evaluate_customer_security(
            db,
            customer_id=customer_id,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (InvalidRuleConfigError, UnsupportedRuleTargetError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    detection_results = [*tx_results, *ato_results]
    correlation_results = correlation_engine.evaluate_customer(
        db,
        customer_id=customer_id,
        detection_results=detection_results,
        window_minutes=request.correlation_window_minutes,
        persist=True,
    )

    matched_fingerprints = [
        item.correlation_fingerprint for item in correlation_results if item.matched
    ]
    correlation_records: list[CorrelationResult] = []
    if matched_fingerprints:
        correlation_records = list(
            db.scalars(
                select(CorrelationResult).where(
                    CorrelationResult.correlation_fingerprint.in_(matched_fingerprints)
                )
            ).all()
        )

    rule_weights = dict(
        db.execute(select(FraudRule.rule_code, FraudRule.default_risk_score)).all()
    )
    config = load_scoring_config(db)

    scoring = risk_engine.score(
        customer_id=customer_id,
        detection_results=detection_results,
        correlation_results=correlation_results,
        rule_weights=rule_weights,
        config=config,
    )

    assessment = RiskAssessment(
        customer_id=customer_id,
        overall_score=scoring.overall_score,
        risk_level=scoring.risk_level,
        contributing_rule_codes=list(scoring.contributing_rule_codes),
        rule_contributions=[c.model_dump(mode="json") for c in scoring.rule_contributions],
        correlation_contribution=scoring.correlation_contribution,
        correlation_ids=[str(record.id) for record in correlation_records],
        explanation=scoring.explanation,
        evaluated_at=scoring.evaluated_at,
    )
    db.add(assessment)
    db.flush()

    alert, created = alert_service.create_or_deduplicate_alert(
        db,
        customer_id=customer_id,
        risk_assessment=assessment,
        correlation_records=correlation_records,
        detection_results=detection_results,
        dedup_window_minutes=request.dedup_window_minutes,
    )

    db.commit()
    db.refresh(assessment)
    if alert is not None:
        db.refresh(alert)

    return RiskEvaluateResponse(
        assessment=RiskAssessmentOut.model_validate(assessment),
        scoring=scoring,
        correlations=correlation_results,
        alert=AlertOut.model_validate(alert) if alert is not None else None,
        alert_created=created,
        alert_deduplicated=alert is not None and not created,
    )


@router.get("/customers/{customer_id}/latest", response_model=RiskAssessmentOut)
def get_latest_customer_risk(
    customer_id: uuid.UUID,
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> RiskAssessmentOut:
    """Return the most recent persisted RiskAssessment for a customer."""
    assessment = db.scalar(
        select(RiskAssessment)
        .where(RiskAssessment.customer_id == customer_id)
        .order_by(RiskAssessment.evaluated_at.desc(), RiskAssessment.created_at.desc())
    )
    if assessment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No risk assessment found for customer {customer_id}.",
        )
    return RiskAssessmentOut.model_validate(assessment)


@router.get("/config", response_model=RiskScoringConfigData)
def get_risk_scoring_config(
    _: User = Depends(require_analyst_or_admin),
    db: Session = Depends(get_db),
) -> RiskScoringConfigData:
    """Return the active risk scoring configuration."""
    return load_scoring_config(db)


@router.put("/config", response_model=RiskScoringConfigData)
def update_risk_scoring_config(
    payload: RiskScoringConfigData,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> RiskScoringConfigData:
    """Validate and persist updated risk scoring configuration (Admin only)."""
    save_scoring_config(db, payload)
    return load_scoring_config(db)
