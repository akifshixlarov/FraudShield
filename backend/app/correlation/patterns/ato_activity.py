"""CORR_ATO_ACTIVITY correlation pattern."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import ClassVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.correlation.base import (
    BaseCorrelationPattern,
    CorrelationPatternResult,
    ensure_utc,
    matched_results_for_customer,
)
from app.detection.base import RuleEvaluationResult
from app.models.beneficiary import Beneficiary
from app.models.login_event import LoginEvent
from app.models.security_event import CustomerSecurityEvent
from app.models.transaction import Transaction


@dataclass(frozen=True)
class _AtoIndicator:
    indicator_key: str
    timestamp: datetime
    rule_code: str | None = None
    login_event_id: uuid.UUID | None = None
    security_event_id: uuid.UUID | None = None
    transaction_id: uuid.UUID | None = None


class AccountTakeoverActivityPattern(BaseCorrelationPattern):
    """Correlate 2+ Account Takeover indicators within a UTC time window."""

    pattern_code: ClassVar[str] = "CORR_ATO_ACTIVITY"
    pattern_name: ClassVar[str] = "Coordinated Account Takeover Activity"
    default_window_minutes: ClassVar[int] = 120

    def evaluate(
        self,
        db: Session,
        *,
        customer_id: uuid.UUID,
        detection_results: Sequence[RuleEvaluationResult],
        window_minutes: int,
    ) -> CorrelationPatternResult:
        """Correlate 2+ ATO rule signals and/or security events for customer_id."""
        ato_matches = [
            res
            for res in matched_results_for_customer(detection_results, customer_id)
            if res.rule_category == "ACCOUNT_TAKEOVER"
        ]

        logins = list(
            db.scalars(
                select(LoginEvent)
                .where(LoginEvent.customer_id == customer_id)
                .order_by(LoginEvent.event_timestamp.desc())
            ).all()
        )
        logins_by_id = {ev.id: ev for ev in logins}

        sec_events = list(
            db.scalars(
                select(CustomerSecurityEvent)
                .where(CustomerSecurityEvent.customer_id == customer_id)
                .order_by(CustomerSecurityEvent.event_timestamp.desc())
            ).all()
        )
        beneficiaries = list(
            db.scalars(
                select(Beneficiary)
                .where(Beneficiary.customer_id == customer_id)
                .order_by(Beneficiary.created_at.desc())
            ).all()
        )

        candidate_tx_ids = {
            res.related_transaction_id
            for res in ato_matches
            if res.related_transaction_id is not None
        }
        tx_by_id: dict[uuid.UUID, Transaction] = {}
        if candidate_tx_ids:
            tx_by_id = {
                tx.id: tx
                for tx in db.scalars(
                    select(Transaction).where(
                        Transaction.customer_id == customer_id,
                        Transaction.id.in_(candidate_tx_ids),
                    )
                ).all()
            }

        indicators: list[_AtoIndicator] = []
        for res in ato_matches:
            login_ev = (
                logins_by_id.get(res.related_login_event_id)
                if res.related_login_event_id is not None
                else None
            )
            tx = (
                tx_by_id.get(res.related_transaction_id)
                if res.related_transaction_id is not None
                else None
            )

            # Skip signals referencing IDs that do not belong to real DB records for this customer.
            if res.related_login_event_id is not None and login_ev is None:
                continue
            if res.related_transaction_id is not None and tx is None:
                continue

            if tx is not None:
                ts = ensure_utc(tx.transaction_timestamp)
            elif login_ev is not None:
                ts = ensure_utc(login_ev.event_timestamp)
            else:
                ts = ensure_utc(res.detection_timestamp)

            indicators.append(
                _AtoIndicator(
                    indicator_key=res.rule_code,
                    timestamp=ts,
                    rule_code=res.rule_code,
                    login_event_id=login_ev.id if login_ev else None,
                    transaction_id=tx.id if tx else None,
                )
            )

        has_password_rule = any(
            ind.rule_code == "ATO_PASSWORD_CHANGE_ACTIVITY" for ind in indicators
        )
        for sec in sec_events:
            indicators.append(
                _AtoIndicator(
                    indicator_key=(
                        "ATO_PASSWORD_CHANGE_ACTIVITY"
                        if has_password_rule
                        else f"SECURITY_EVENT:{sec.event_type}"
                    ),
                    timestamp=ensure_utc(sec.event_timestamp),
                    security_event_id=sec.id,
                )
            )

        if len({ind.indicator_key for ind in indicators}) < 2:
            return self.build_result(
                customer_id=customer_id,
                matched=False,
                window_minutes=window_minutes,
                evidence={
                    "distinct_indicator_count": len({ind.indicator_key for ind in indicators}),
                    "security_event_count": len(sec_events),
                },
                explanation="Fewer than 2 distinct ATO indicators found for customer.",
            )

        unique_end_timestamps = sorted({ind.timestamp for ind in indicators}, reverse=True)
        delta = timedelta(minutes=window_minutes)

        for end_ts in unique_end_timestamps:
            start_ts = end_ts - delta
            in_window = [ind for ind in indicators if start_ts <= ind.timestamp <= end_ts]
            distinct_keys = sorted({ind.indicator_key for ind in in_window})
            if len(distinct_keys) < 2:
                continue

            rule_codes = [ind.rule_code for ind in in_window if ind.rule_code is not None]
            login_ids = [ind.login_event_id for ind in in_window if ind.login_event_id is not None]
            sec_ids = [
                ind.security_event_id for ind in in_window if ind.security_event_id is not None
            ]
            tx_ids = [ind.transaction_id for ind in in_window if ind.transaction_id is not None]

            if "ATO_FAILED_LOGIN_BURST" in rule_codes:
                login_ids.extend(
                    ev.id
                    for ev in logins
                    if ev.authentication_status in ("FAILED", "BLOCKED")
                    and start_ts <= ensure_utc(ev.event_timestamp) <= end_ts
                )

            ben_ids = [
                ben.id
                for ben in beneficiaries
                if start_ts <= ensure_utc(ben.created_at) <= end_ts
            ]

            if not (login_ids or sec_ids or ben_ids or tx_ids):
                continue

            return self.build_result(
                customer_id=customer_id,
                matched=True,
                window_minutes=window_minutes,
                matched_rule_codes=rule_codes,
                source_transaction_ids=tx_ids,
                source_login_event_ids=login_ids,
                source_security_event_ids=sec_ids,
                source_beneficiary_ids=ben_ids,
                evidence={
                    "distinct_indicator_count": len(distinct_keys),
                    "indicators": distinct_keys,
                    "login_event_count": len(set(login_ids)),
                    "security_event_count": len(set(sec_ids)),
                    "beneficiary_count": len(set(ben_ids)),
                    "window_start": start_ts.isoformat(),
                    "window_end": end_ts.isoformat(),
                },
                explanation=(
                    f"Correlated {len(distinct_keys)} ATO indicators ({', '.join(distinct_keys)}) "
                    f"for customer within {window_minutes} minutes."
                ),
                correlation_timestamp=end_ts,
            )

        return self.build_result(
            customer_id=customer_id,
            matched=False,
            window_minutes=window_minutes,
            evidence={"distinct_indicator_count": len({ind.indicator_key for ind in indicators})},
            explanation=(
                f"Fewer than 2 distinct ATO indicators occurred within a "
                f"{window_minutes}-minute window."
            ),
        )
