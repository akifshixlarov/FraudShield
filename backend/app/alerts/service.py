"""Alert lifecycle management, deduplication, and query service."""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.correlation.base import CorrelationPatternResult
from app.db.base import utc_now
from app.detection.base import RuleEvaluationResult
from app.models.correlation_result import CorrelationResult
from app.models.fraud_alert import FraudAlert
from app.models.risk_assessment import RiskAssessment


class AlertNotFoundError(Exception):
    """Raised when a requested fraud alert cannot be found."""


class InvalidAlertTransitionError(ValueError):
    """Raised when an alert lifecycle transition is not permitted."""


def compute_alert_dedup_key(
    customer_id: uuid.UUID,
    rule_codes: Iterable[str],
    correlation_fingerprints: Iterable[str],
    tx_ids: Iterable[uuid.UUID | str],
) -> str:
    """Compute a deterministic SHA-256 deduplication key for an alert."""
    payload = {
        "customer_id": str(customer_id),
        "rule_codes": sorted({str(code) for code in rule_codes}),
        "correlation_fingerprints": sorted({str(fp) for fp in correlation_fingerprints}),
        "tx_ids": sorted({str(uid) for uid in tx_ids}),
    }
    canonical = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _extract_correlation_metadata(
    correlation_records: Sequence[CorrelationResult | CorrelationPatternResult],
) -> tuple[list[str], list[str], list[str], uuid.UUID | None]:
    """Extract fingerprints, pattern codes, tx IDs, and primary CorrelationResult ID."""
    fingerprints: set[str] = set()
    pattern_codes: set[str] = set()
    tx_ids: set[str] = set()
    first_orm_id: uuid.UUID | None = None

    for record in correlation_records:
        if isinstance(record, CorrelationPatternResult):
            if not record.matched:
                continue
            fingerprints.add(record.correlation_fingerprint)
            pattern_codes.add(record.pattern_code)
            tx_ids.update(str(uid) for uid in record.source_transaction_ids)
        else:
            if first_orm_id is None:
                first_orm_id = record.id
            fingerprints.add(record.correlation_fingerprint)
            pattern_codes.add(record.pattern_code)
            tx_ids.update(str(uid) for uid in record.source_transaction_ids)

    return (
        sorted(fingerprints),
        sorted(pattern_codes),
        sorted(tx_ids),
        first_orm_id,
    )


class AlertService:
    """Service managing fraud alert creation, deduplication, triage transitions, and listing."""

    def create_or_deduplicate_alert(
        self,
        db: Session,
        *,
        customer_id: uuid.UUID,
        risk_assessment: RiskAssessment,
        correlation_records: Sequence[CorrelationResult | CorrelationPatternResult],
        detection_results: Sequence[RuleEvaluationResult],
        dedup_window_minutes: int = 60,
    ) -> tuple[FraudAlert | None, bool]:
        """Create a fraud alert when threshold/correlation criteria met, or return active duplicate."""
        (
            correlation_fingerprints,
            matched_pattern_codes,
            corr_tx_ids,
            first_correlation_id,
        ) = _extract_correlation_metadata(correlation_records)

        if risk_assessment.overall_score < 30 and not correlation_fingerprints:
            return None, False

        rule_codes = sorted(
            {
                *(r.rule_code for r in detection_results if r.matched),
                *risk_assessment.contributing_rule_codes,
            }
        )
        tx_ids = sorted(
            {
                *(
                    str(r.related_transaction_id)
                    for r in detection_results
                    if r.matched and r.related_transaction_id is not None
                ),
                *corr_tx_ids,
            }
        )

        dedup_key = compute_alert_dedup_key(
            customer_id=customer_id,
            rule_codes=rule_codes,
            correlation_fingerprints=correlation_fingerprints,
            tx_ids=tx_ids,
        )

        if db.bind is not None and db.bind.dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": dedup_key})

        cutoff = utc_now() - timedelta(minutes=dedup_window_minutes)
        existing = db.scalar(
            select(FraudAlert)
            .where(
                FraudAlert.customer_id == customer_id,
                FraudAlert.dedup_key == dedup_key,
                FraudAlert.created_at >= cutoff,
                FraudAlert.status != "RESOLVED",
            )
            .order_by(FraudAlert.created_at.desc())
        )
        if existing is not None:
            return existing, False

        title = (
            f"{risk_assessment.risk_level} Risk Fraud Alert "
            f"(Score {risk_assessment.overall_score})"
        )[:200]
        evidence: dict[str, Any] = {
            "risk_assessment_id": str(risk_assessment.id),
            "overall_score": risk_assessment.overall_score,
            "risk_level": risk_assessment.risk_level,
            "contributing_rule_codes": list(risk_assessment.contributing_rule_codes),
            "correlation_fingerprints": correlation_fingerprints,
            "matched_pattern_codes": matched_pattern_codes,
            "dedup_window_minutes": dedup_window_minutes,
        }

        alert = FraudAlert(
            customer_id=customer_id,
            risk_assessment_id=risk_assessment.id,
            correlation_result_id=first_correlation_id,
            dedup_key=dedup_key,
            related_transaction_ids=tx_ids,
            related_rule_codes=rule_codes,
            risk_score=risk_assessment.overall_score,
            risk_level=risk_assessment.risk_level,
            priority=risk_assessment.risk_level,
            status="NEW",
            title=title,
            description=risk_assessment.explanation,
            evidence=evidence,
        )
        db.add(alert)
        db.flush()
        return alert, True

    def get_alert(self, db: Session, alert_id: uuid.UUID, *, for_update: bool = False) -> FraudAlert:
        """Retrieve a FraudAlert by ID or raise AlertNotFoundError."""
        if for_update:
            alert = db.scalar(
                select(FraudAlert).where(FraudAlert.id == alert_id).with_for_update()
            )
        else:
            alert = db.get(FraudAlert, alert_id)
        if alert is None:
            raise AlertNotFoundError(f"FraudAlert {alert_id} was not found.")
        return alert

    def acknowledge_alert(
        self,
        db: Session,
        alert_id: uuid.UUID,
        actor_user_id: uuid.UUID,
    ) -> FraudAlert:
        """Transition an alert from NEW to ACKNOWLEDGED with actor/timestamp tracking."""
        alert = self.get_alert(db, alert_id, for_update=True)
        if alert.status != "NEW":
            raise InvalidAlertTransitionError(
                f"Cannot acknowledge alert in status '{alert.status}'; expected 'NEW'."
            )
        alert.status = "ACKNOWLEDGED"
        alert.acknowledged_by = actor_user_id
        alert.acknowledged_at = utc_now()
        db.flush()
        return alert

    def resolve_alert(
        self,
        db: Session,
        alert_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        resolution_note: str | None = None,
    ) -> FraudAlert:
        """Transition an alert from ACKNOWLEDGED to RESOLVED with actor/timestamp tracking."""
        alert = self.get_alert(db, alert_id, for_update=True)
        if alert.status != "ACKNOWLEDGED":
            raise InvalidAlertTransitionError(
                f"Cannot resolve alert in status '{alert.status}'; expected 'ACKNOWLEDGED'."
            )
        alert.status = "RESOLVED"
        alert.resolved_by = actor_user_id
        alert.resolved_at = utc_now()
        alert.resolution_note = resolution_note
        db.flush()
        return alert

    def list_alerts(
        self,
        db: Session,
        *,
        status: str | None = None,
        risk_level: str | None = None,
        priority: str | None = None,
        customer_id: uuid.UUID | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[FraudAlert], int]:
        """List fraud alerts with optional filters and deterministic pagination."""
        conditions = []
        if status is not None:
            conditions.append(FraudAlert.status == status)
        if risk_level is not None:
            conditions.append(FraudAlert.risk_level == risk_level)
        if priority is not None:
            conditions.append(FraudAlert.priority == priority)
        if customer_id is not None:
            conditions.append(FraudAlert.customer_id == customer_id)
        if start_date is not None:
            conditions.append(FraudAlert.created_at >= start_date)
        if end_date is not None:
            conditions.append(FraudAlert.created_at <= end_date)

        count_stmt = select(func.count()).select_from(FraudAlert)
        data_stmt = select(FraudAlert)
        if conditions:
            count_stmt = count_stmt.where(*conditions)
            data_stmt = data_stmt.where(*conditions)

        total = db.scalar(count_stmt) or 0
        items = list(
            db.scalars(
                data_stmt.order_by(FraudAlert.created_at.desc(), FraudAlert.id.asc())
                .limit(limit)
                .offset(offset)
            ).all()
        )
        return items, total
