"""Phase 6 Fraud Analytics service using SQLAlchemy 2.x aggregations."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.schemas import (
    AtoAnalyticsOut,
    FalsePositiveAnalyticsOut,
    FraudAnalyticsOut,
    RiskAnalyticsOut,
    RiskOutcomeCrossTab,
    RiskTrendBucket,
    RuleEffectivenessItem,
    RuleEffectivenessOut,
    RuleFalsePositiveStat,
)
from app.models.device import Device
from app.models.fraud_alert import FraudAlert
from app.models.fraud_case import CaseAlertLink, FraudCase
from app.models.fraud_rule import FraudRule
from app.models.login_event import LoginEvent
from app.models.security_event import CustomerSecurityEvent
from app.models.transaction import Transaction
from app.schemas.dashboard import CountBucket, TimeSeriesBucket

_RISK_LEVELS: tuple[str, ...] = ("LOW", "MEDIUM", "HIGH", "CRITICAL")
_HIGH_RISK_LEVELS: frozenset[str] = frozenset({"HIGH", "CRITICAL"})
_SUSPICIOUS_TX_STATUSES: tuple[str, ...] = ("DECLINED", "REJECTED")
_FAILED_AUTH_STATUSES: tuple[str, ...] = ("FAILED", "BLOCKED")
_SCORE_BUCKETS: tuple[tuple[str, int, int], ...] = (
    ("0-29", 0, 29),
    ("30-59", 30, 59),
    ("60-79", 60, 79),
    ("80-100", 80, 100),
)

_FALSE_POSITIVE_FORMULA_DESCRIPTION = (
    "false_positive_rate_percent = round((resolved_false_positive_alerts / total_alerts) * 100, 2) "
    "if total_alerts > 0 else 0.0, where resolved_false_positive_alerts counts distinct alerts "
    "linked via CaseAlertLink to a FraudCase with resolution_outcome == 'FALSE_POSITIVE'. "
    "Unresolved alerts are never classified as false positives."
)


def _normalize_utc(dt: datetime | None) -> datetime | None:
    """Normalize a datetime to UTC, treating naive datetimes as UTC."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _date_filters(
    column: Any,
    start_date: datetime | None,
    end_date: datetime | None,
) -> list[Any]:
    """Build SQLAlchemy >= / <= filters for a timestamp column."""
    filters: list[Any] = []
    start_utc = _normalize_utc(start_date)
    end_utc = _normalize_utc(end_date)
    if start_utc is not None:
        filters.append(column >= start_utc)
    if end_utc is not None:
        filters.append(column <= end_utc)
    return filters


def _to_utc_date_str(dt: datetime) -> str:
    """Convert a datetime to an ISO-8601 UTC date string (YYYY-MM-DD)."""
    if dt.tzinfo is None:
        return dt.date().isoformat()
    return dt.astimezone(timezone.utc).date().isoformat()


def _has_rule_prefix(rule_codes: list[str] | None, prefix: str) -> bool:
    """Return True if any rule code in the list starts with the given prefix."""
    if not rule_codes:
        return False
    return any(isinstance(code, str) and code.startswith(prefix) for code in rule_codes)


def _score_bucket_label(score: int) -> str:
    """Map an integer risk score (0-100) to its configured distribution bucket."""
    for label, low, high in _SCORE_BUCKETS:
        if low <= score <= high:
            return label
    return "80-100" if score > 100 else "0-29"


class AnalyticsService:
    """Read-only analytical aggregations over stored FraudShield records."""

    @staticmethod
    def get_fraud_analytics(
        db: Session,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> FraudAnalyticsOut:
        """Compute transaction fraud metrics, status breakdown, and alert time-series."""
        tx_filters = _date_filters(Transaction.transaction_timestamp, start_date, end_date)
        alert_filters = _date_filters(FraudAlert.created_at, start_date, end_date)

        total_transactions = (
            db.scalar(select(func.count(Transaction.id)).where(*tx_filters)) or 0
        )

        tx_status_rows = db.execute(
            select(Transaction.transaction_status, func.count(Transaction.id))
            .where(*tx_filters)
            .group_by(Transaction.transaction_status)
            .order_by(func.count(Transaction.id).desc(), Transaction.transaction_status.asc())
        ).all()
        transactions_by_status = [
            CountBucket(label=str(status), count=int(count))
            for status, count in tx_status_rows
        ]

        declined_tx_ids = {
            str(tx_id)
            for tx_id in db.scalars(
                select(Transaction.id).where(
                    *tx_filters,
                    Transaction.transaction_status.in_(_SUSPICIOUS_TX_STATUSES),
                )
            ).all()
        }

        alert_rows = db.execute(
            select(
                FraudAlert.related_transaction_ids,
                FraudAlert.related_rule_codes,
                FraudAlert.risk_level,
                FraudAlert.created_at,
            ).where(*alert_filters)
        ).all()

        alert_tx_ids: set[str] = set()
        high_risk_tx_ids: set[str] = set()
        transaction_fraud_alerts = 0
        daily_alert_counts: dict[str, int] = defaultdict(int)

        for rel_tx_ids, rel_rule_codes, risk_level, created_at in alert_rows:
            tx_id_strs = [str(tid) for tid in (rel_tx_ids or []) if tid]
            alert_tx_ids.update(tx_id_strs)
            if risk_level in _HIGH_RISK_LEVELS:
                high_risk_tx_ids.update(tx_id_strs)
            if _has_rule_prefix(rel_rule_codes, "TXN_"):
                transaction_fraud_alerts += 1
            if created_at is not None:
                daily_alert_counts[_to_utc_date_str(created_at)] += 1

        fraud_alerts_over_time = [
            TimeSeriesBucket(date=date_str, count=count)
            for date_str, count in sorted(daily_alert_counts.items())
        ]

        return FraudAnalyticsOut(
            total_transactions=int(total_transactions),
            suspicious_transactions=len(alert_tx_ids | declined_tx_ids),
            transaction_fraud_alerts=transaction_fraud_alerts,
            high_risk_transactions=len(high_risk_tx_ids),
            transactions_by_status=transactions_by_status,
            fraud_alerts_over_time=fraud_alerts_over_time,
        )

    @staticmethod
    def get_ato_analytics(
        db: Session,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> AtoAnalyticsOut:
        """Compute account takeover (ATO) login, device, security event, and alert trends."""
        login_filters = _date_filters(LoginEvent.event_timestamp, start_date, end_date)
        sec_filters = _date_filters(CustomerSecurityEvent.event_timestamp, start_date, end_date)
        alert_filters = _date_filters(FraudAlert.created_at, start_date, end_date)

        total_login_events = (
            db.scalar(select(func.count(LoginEvent.id)).where(*login_filters)) or 0
        )

        failed_or_blocked_logins = (
            db.scalar(
                select(func.count(LoginEvent.id)).where(
                    *login_filters,
                    LoginEvent.authentication_status.in_(_FAILED_AUTH_STATUSES),
                )
            )
            or 0
        )

        untrusted_device_logins = (
            db.scalar(
                select(func.count(LoginEvent.id))
                .join(Device, LoginEvent.device_id == Device.id)
                .where(*login_filters, Device.is_trusted.is_(False))
            )
            or 0
        )

        password_change_events = (
            db.scalar(select(func.count(CustomerSecurityEvent.id)).where(*sec_filters)) or 0
        )

        alert_rows = db.execute(
            select(FraudAlert.related_rule_codes, FraudAlert.created_at).where(*alert_filters)
        ).all()

        ato_alerts = 0
        ato_daily_counts: dict[str, int] = defaultdict(int)
        for rel_rule_codes, created_at in alert_rows:
            if _has_rule_prefix(rel_rule_codes, "ATO_"):
                ato_alerts += 1
                if created_at is not None:
                    ato_daily_counts[_to_utc_date_str(created_at)] += 1

        ato_trends_over_time = [
            TimeSeriesBucket(date=date_str, count=count)
            for date_str, count in sorted(ato_daily_counts.items())
        ]

        return AtoAnalyticsOut(
            total_login_events=int(total_login_events),
            failed_or_blocked_logins=int(failed_or_blocked_logins),
            ato_alerts=ato_alerts,
            untrusted_device_logins=int(untrusted_device_logins),
            password_change_events=int(password_change_events),
            ato_trends_over_time=ato_trends_over_time,
        )

    @staticmethod
    def get_risk_analytics(
        db: Session,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> RiskAnalyticsOut:
        """Compute risk level counts, score distribution, daily score trends, and outcome cross-tab."""
        alert_filters = _date_filters(FraudAlert.created_at, start_date, end_date)

        alert_rows = db.execute(
            select(FraudAlert.risk_level, FraudAlert.risk_score, FraudAlert.created_at).where(
                *alert_filters
            )
        ).all()

        level_counts: dict[str, int] = {level: 0 for level in _RISK_LEVELS}
        bucket_counts: dict[str, int] = {label: 0 for label, _, _ in _SCORE_BUCKETS}
        daily_scores: dict[str, list[int]] = defaultdict(list)

        for risk_level, risk_score, created_at in alert_rows:
            if risk_level in level_counts:
                level_counts[risk_level] += 1
            else:
                level_counts[str(risk_level)] = level_counts.get(str(risk_level), 0) + 1

            bucket_counts[_score_bucket_label(int(risk_score))] += 1

            if created_at is not None:
                daily_scores[_to_utc_date_str(created_at)].append(int(risk_score))

        alerts_by_risk_level = [
            CountBucket(label=level, count=level_counts.get(level, 0)) for level in _RISK_LEVELS
        ]
        risk_score_distribution = [
            CountBucket(label=label, count=bucket_counts[label]) for label, _, _ in _SCORE_BUCKETS
        ]
        risk_trends_over_time = [
            RiskTrendBucket(
                date=date_str,
                average_score=round(sum(scores) / len(scores), 2),
                count=len(scores),
            )
            for date_str, scores in sorted(daily_scores.items())
        ]

        cross_rows = db.execute(
            select(
                FraudAlert.risk_level,
                FraudCase.resolution_outcome,
                func.count(FraudAlert.id),
            )
            .join(CaseAlertLink, CaseAlertLink.alert_id == FraudAlert.id)
            .join(FraudCase, CaseAlertLink.case_id == FraudCase.id)
            .where(*alert_filters)
            .group_by(FraudAlert.risk_level, FraudCase.resolution_outcome)
        ).all()

        level_order = {level: idx for idx, level in enumerate(_RISK_LEVELS)}
        risk_level_vs_case_outcome = sorted(
            [
                RiskOutcomeCrossTab(
                    risk_level=str(risk_level),
                    resolution_outcome=str(outcome) if outcome is not None else "UNRESOLVED",
                    count=int(count),
                )
                for risk_level, outcome, count in cross_rows
            ],
            key=lambda item: (
                level_order.get(item.risk_level, len(_RISK_LEVELS)),
                item.resolution_outcome,
            ),
        )

        return RiskAnalyticsOut(
            alerts_by_risk_level=alerts_by_risk_level,
            risk_score_distribution=risk_score_distribution,
            risk_trends_over_time=risk_trends_over_time,
            risk_level_vs_case_outcome=risk_level_vs_case_outcome,
        )

    @staticmethod
    def get_false_positive_analytics(
        db: Session,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> FalsePositiveAnalyticsOut:
        """Compute false positive rate using only resolved FALSE_POSITIVE cases."""
        alert_filters = _date_filters(FraudAlert.created_at, start_date, end_date)

        alert_rows = db.execute(
            select(FraudAlert.id, FraudAlert.related_rule_codes).where(*alert_filters)
        ).all()
        total_alerts = len(alert_rows)

        fp_alert_ids = set(
            db.scalars(
                select(FraudAlert.id)
                .join(CaseAlertLink, CaseAlertLink.alert_id == FraudAlert.id)
                .join(FraudCase, CaseAlertLink.case_id == FraudCase.id)
                .where(*alert_filters, FraudCase.resolution_outcome == "FALSE_POSITIVE")
                .distinct()
            ).all()
        )
        resolved_false_positive_alerts = len(fp_alert_ids)
        false_positive_rate_percent = (
            round((resolved_false_positive_alerts / total_alerts) * 100, 2)
            if total_alerts > 0
            else 0.0
        )

        rule_name_map = {
            rule_code: rule_name
            for rule_code, rule_name in db.execute(
                select(FraudRule.rule_code, FraudRule.rule_name)
            ).all()
        }

        rule_alert_counts: dict[str, int] = defaultdict(int)
        rule_fp_counts: dict[str, int] = defaultdict(int)

        for alert_id, rel_rule_codes in alert_rows:
            is_fp = alert_id in fp_alert_ids
            unique_codes = {
                str(code) for code in (rel_rule_codes or []) if isinstance(code, str) and code
            }
            for code in unique_codes:
                rule_alert_counts[code] += 1
                if is_fp:
                    rule_fp_counts[code] += 1

        by_rule = sorted(
            [
                RuleFalsePositiveStat(
                    rule_code=code,
                    rule_name=rule_name_map.get(code, code),
                    alert_count=alert_count,
                    false_positive_count=rule_fp_counts.get(code, 0),
                    false_positive_rate_percent=(
                        round((rule_fp_counts.get(code, 0) / alert_count) * 100, 2)
                        if alert_count > 0
                        else 0.0
                    ),
                )
                for code, alert_count in rule_alert_counts.items()
            ],
            key=lambda item: (-item.false_positive_count, -item.alert_count, item.rule_code),
        )

        return FalsePositiveAnalyticsOut(
            total_alerts=total_alerts,
            resolved_false_positive_alerts=resolved_false_positive_alerts,
            false_positive_rate_percent=false_positive_rate_percent,
            formula_description=_FALSE_POSITIVE_FORMULA_DESCRIPTION,
            by_rule=by_rule,
        )

    @staticmethod
    def get_rule_effectiveness(
        db: Session,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> RuleEffectivenessOut:
        """Compute alert, linked case, confirmed fraud, and false positive counts per FraudRule."""
        alert_filters = _date_filters(FraudAlert.created_at, start_date, end_date)

        rules = db.scalars(select(FraudRule).order_by(FraudRule.rule_code.asc())).all()

        alert_rows = db.execute(
            select(
                FraudAlert.id,
                FraudAlert.related_rule_codes,
                CaseAlertLink.case_id,
                FraudCase.resolution_outcome,
            )
            .outerjoin(CaseAlertLink, CaseAlertLink.alert_id == FraudAlert.id)
            .outerjoin(FraudCase, CaseAlertLink.case_id == FraudCase.id)
            .where(*alert_filters)
        ).all()

        rule_alerts: dict[str, set[Any]] = defaultdict(set)
        rule_cases: dict[str, set[Any]] = defaultdict(set)
        rule_confirmed: dict[str, set[Any]] = defaultdict(set)
        rule_fp: dict[str, set[Any]] = defaultdict(set)

        for alert_id, rel_rule_codes, case_id, resolution_outcome in alert_rows:
            unique_codes = {
                str(code) for code in (rel_rule_codes or []) if isinstance(code, str) and code
            }
            for code in unique_codes:
                rule_alerts[code].add(alert_id)
                if case_id is not None:
                    rule_cases[code].add(case_id)
                if resolution_outcome == "FRAUD_CONFIRMED":
                    rule_confirmed[code].add(alert_id)
                elif resolution_outcome == "FALSE_POSITIVE":
                    rule_fp[code].add(alert_id)

        items = [
            RuleEffectivenessItem(
                rule_code=rule.rule_code,
                rule_name=rule.rule_name,
                rule_category=rule.rule_category,
                is_enabled=rule.is_enabled,
                alert_count=len(rule_alerts.get(rule.rule_code, set())),
                linked_case_count=len(rule_cases.get(rule.rule_code, set())),
                confirmed_fraud_count=len(rule_confirmed.get(rule.rule_code, set())),
                false_positive_count=len(rule_fp.get(rule.rule_code, set())),
            )
            for rule in rules
        ]

        return RuleEffectivenessOut(
            total_rules=len(items),
            rules=items,
        )
