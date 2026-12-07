"""Shared contracts, fingerprinting, and base classes for event correlation patterns."""

from __future__ import annotations

import hashlib
import json
import uuid
from abc import ABC, abstractmethod
from collections.abc import Iterable, Sequence
from datetime import datetime, timezone
from typing import Any, ClassVar

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.detection.base import RuleEvaluationResult


def utc_now() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime) -> datetime:
    """Normalize naive or offset-aware datetimes to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def dedupe_uuids(ids: Iterable[uuid.UUID | None]) -> list[uuid.UUID]:
    """Return unique non-null UUIDs sorted deterministically by string representation."""
    unique = {uid for uid in ids if uid is not None}
    return sorted(unique, key=str)


def matched_results_for_customer(
    detection_results: Sequence[RuleEvaluationResult],
    customer_id: uuid.UUID,
) -> list[RuleEvaluationResult]:
    """Filter detection results to matched rules belonging strictly to customer_id."""
    return [
        result
        for result in detection_results
        if result.matched and result.customer_id == customer_id
    ]


def compute_correlation_fingerprint(
    customer_id: uuid.UUID,
    pattern_code: str,
    tx_ids: Iterable[uuid.UUID],
    login_ids: Iterable[uuid.UUID],
    sec_ids: Iterable[uuid.UUID],
    ben_ids: Iterable[uuid.UUID],
) -> str:
    """Compute a deterministic SHA-256 fingerprint over sorted source UUID strings."""
    payload = {
        "customer_id": str(customer_id),
        "pattern_code": pattern_code,
        "tx_ids": sorted({str(uid) for uid in tx_ids}),
        "login_ids": sorted({str(uid) for uid in login_ids}),
        "sec_ids": sorted({str(uid) for uid in sec_ids}),
        "ben_ids": sorted({str(uid) for uid in ben_ids}),
    }
    canonical = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class CorrelationPatternResult(BaseModel):
    """Explainable output produced by evaluating a multi-event correlation pattern."""

    pattern_code: str
    pattern_name: str
    matched: bool
    customer_id: uuid.UUID
    correlation_fingerprint: str
    window_minutes: int
    matched_rule_codes: list[str] = Field(default_factory=list)
    source_transaction_ids: list[uuid.UUID] = Field(default_factory=list)
    source_login_event_ids: list[uuid.UUID] = Field(default_factory=list)
    source_security_event_ids: list[uuid.UUID] = Field(default_factory=list)
    source_beneficiary_ids: list[uuid.UUID] = Field(default_factory=list)
    evidence: dict[str, Any] = Field(default_factory=dict)
    explanation: str
    correlation_timestamp: datetime


class BaseCorrelationPattern(ABC):
    """Abstract base class for deterministic multi-event correlation patterns."""

    pattern_code: ClassVar[str]
    pattern_name: ClassVar[str]
    default_window_minutes: ClassVar[int]

    def build_result(
        self,
        *,
        customer_id: uuid.UUID,
        matched: bool,
        window_minutes: int,
        matched_rule_codes: Iterable[str] = (),
        source_transaction_ids: Iterable[uuid.UUID | None] = (),
        source_login_event_ids: Iterable[uuid.UUID | None] = (),
        source_security_event_ids: Iterable[uuid.UUID | None] = (),
        source_beneficiary_ids: Iterable[uuid.UUID | None] = (),
        evidence: dict[str, Any] | None = None,
        explanation: str,
        correlation_timestamp: datetime | None = None,
    ) -> CorrelationPatternResult:
        """Build a standardized CorrelationPatternResult with deterministic fingerprint."""
        tx_ids = dedupe_uuids(source_transaction_ids)
        login_ids = dedupe_uuids(source_login_event_ids)
        sec_ids = dedupe_uuids(source_security_event_ids)
        ben_ids = dedupe_uuids(source_beneficiary_ids)
        rule_codes = sorted({code for code in matched_rule_codes if code})

        fingerprint = compute_correlation_fingerprint(
            customer_id=customer_id,
            pattern_code=self.pattern_code,
            tx_ids=tx_ids,
            login_ids=login_ids,
            sec_ids=sec_ids,
            ben_ids=ben_ids,
        )
        ts = ensure_utc(correlation_timestamp) if correlation_timestamp is not None else utc_now()

        return CorrelationPatternResult(
            pattern_code=self.pattern_code,
            pattern_name=self.pattern_name,
            matched=matched,
            customer_id=customer_id,
            correlation_fingerprint=fingerprint,
            window_minutes=window_minutes,
            matched_rule_codes=rule_codes,
            source_transaction_ids=tx_ids,
            source_login_event_ids=login_ids,
            source_security_event_ids=sec_ids,
            source_beneficiary_ids=ben_ids,
            evidence=evidence or {},
            explanation=explanation,
            correlation_timestamp=ts,
        )

    @abstractmethod
    def evaluate(
        self,
        db: Session,
        *,
        customer_id: uuid.UUID,
        detection_results: Sequence[RuleEvaluationResult],
        window_minutes: int,
    ) -> CorrelationPatternResult:
        """Evaluate the correlation pattern for a single customer within window_minutes."""
