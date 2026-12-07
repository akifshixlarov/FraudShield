"""Pydantic v2 schemas for Phase 6 Fraud Analytics."""

from __future__ import annotations

from pydantic import BaseModel

from app.schemas.dashboard import CountBucket, TimeSeriesBucket


class FraudAnalyticsOut(BaseModel):
    """Transaction fraud volume, alert counts, and status breakdowns."""

    total_transactions: int
    suspicious_transactions: int
    transaction_fraud_alerts: int
    high_risk_transactions: int
    transactions_by_status: list[CountBucket]
    fraud_alerts_over_time: list[TimeSeriesBucket]


class AtoAnalyticsOut(BaseModel):
    """Account takeover (ATO) telemetry and alert trends."""

    total_login_events: int
    failed_or_blocked_logins: int
    ato_alerts: int
    untrusted_device_logins: int
    password_change_events: int
    ato_trends_over_time: list[TimeSeriesBucket]


class RiskTrendBucket(BaseModel):
    """Daily UTC risk score trend bucket."""

    date: str
    average_score: float
    count: int


class RiskOutcomeCrossTab(BaseModel):
    """Cross-tabulation of alert risk level versus linked case resolution outcome."""

    risk_level: str
    resolution_outcome: str
    count: int


class RiskAnalyticsOut(BaseModel):
    """Risk score distribution, daily trends, and outcome cross-tabulation."""

    alerts_by_risk_level: list[CountBucket]
    risk_score_distribution: list[CountBucket]
    risk_trends_over_time: list[RiskTrendBucket]
    risk_level_vs_case_outcome: list[RiskOutcomeCrossTab]


class RuleFalsePositiveStat(BaseModel):
    """Per-rule false positive rate statistics."""

    rule_code: str
    rule_name: str
    alert_count: int
    false_positive_count: int
    false_positive_rate_percent: float


class FalsePositiveAnalyticsOut(BaseModel):
    """False positive rate analytics derived strictly from resolved FALSE_POSITIVE cases."""

    total_alerts: int
    resolved_false_positive_alerts: int
    false_positive_rate_percent: float
    formula_description: str
    by_rule: list[RuleFalsePositiveStat]


class RuleEffectivenessItem(BaseModel):
    """Effectiveness metrics for a single configured fraud rule."""

    rule_code: str
    rule_name: str
    rule_category: str
    is_enabled: bool
    alert_count: int
    linked_case_count: int
    confirmed_fraud_count: int
    false_positive_count: int


class RuleEffectivenessOut(BaseModel):
    """Rule effectiveness summary across all configured fraud rules."""

    total_rules: int
    rules: list[RuleEffectivenessItem]
