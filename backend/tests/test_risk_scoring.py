"""Unit tests for Phase 3 RiskScoringEngine and RiskScoringConfigData."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal

import pytest
from pydantic import ValidationError

from app.detection.base import RuleEvaluationResult
from app.risk_scoring.engine import RiskScoringEngine
from app.risk_scoring.schemas import RiskScoringConfigData

FIXED_TS = datetime(2026, 12, 6, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture(scope="session", autouse=True)
def apply_test_migrations() -> None:
    """Bypass PostgreSQL Alembic migrations for pure unit tests."""
    return None


def _make_rule_result(
    customer_id: uuid.UUID,
    *,
    rule_code: str,
    rule_category: Literal["TRANSACTION", "ACCOUNT_TAKEOVER"] = "TRANSACTION",
    matched: bool = True,
    explanation: str = "Matched rule",
) -> RuleEvaluationResult:
    return RuleEvaluationResult(
        rule_code=rule_code,
        rule_name=rule_code,
        rule_category=rule_category,
        matched=matched,
        customer_id=customer_id,
        detection_timestamp=FIXED_TS,
        explanation=explanation,
    )


@dataclass
class _StubCorrelation:
    pattern_code: str
    matched: bool = True


def test_zero_detection_results_returns_zero_low() -> None:
    engine = RiskScoringEngine()
    customer_id = uuid.uuid4()

    result = engine.score(
        customer_id=customer_id,
        detection_results=[],
        correlation_results=[],
        evaluated_at=FIXED_TS,
    )

    assert result.customer_id == customer_id
    assert result.overall_score == 0
    assert result.risk_level == "LOW"
    assert result.contributing_rule_codes == []
    assert result.rule_contributions == []
    assert result.correlation_contribution == 0
    assert result.matched_correlation_patterns == []
    assert "0/100 (LOW)" in result.explanation


def test_unmatched_rules_are_ignored() -> None:
    engine = RiskScoringEngine()
    customer_id = uuid.uuid4()

    result = engine.score(
        customer_id=customer_id,
        detection_results=[
            _make_rule_result(customer_id, rule_code="TXN_VELOCITY", matched=False),
            _make_rule_result(
                customer_id,
                rule_code="ATO_NEW_DEVICE",
                rule_category="ACCOUNT_TAKEOVER",
                matched=False,
            ),
        ],
        evaluated_at=FIXED_TS,
    )

    assert result.overall_score == 0
    assert result.risk_level == "LOW"
    assert result.contributing_rule_codes == []


def test_single_detection_result_and_default_weight() -> None:
    engine = RiskScoringEngine()
    customer_id = uuid.uuid4()

    # Default weight when rule_weights is not provided is 25
    result_default = engine.score(
        customer_id=customer_id,
        detection_results=[
            _make_rule_result(customer_id, rule_code="TXN_VELOCITY"),
        ],
        evaluated_at=FIXED_TS,
    )
    assert result_default.overall_score == 25
    assert result_default.risk_level == "LOW"
    assert result_default.contributing_rule_codes == ["TXN_VELOCITY"]
    assert len(result_default.rule_contributions) == 1
    assert result_default.rule_contributions[0].multiplier == 1.0
    assert result_default.rule_contributions[0].contribution == 25

    # Explicit rule weight of 35 -> MEDIUM
    result_weighted = engine.score(
        customer_id=customer_id,
        detection_results=[
            _make_rule_result(customer_id, rule_code="TXN_VELOCITY"),
        ],
        rule_weights={"TXN_VELOCITY": 35},
        evaluated_at=FIXED_TS,
    )
    assert result_weighted.overall_score == 35
    assert result_weighted.risk_level == "MEDIUM"


@pytest.mark.parametrize(
    ("weight", "expected_level"),
    [
        (0, "LOW"),
        (29, "LOW"),
        (30, "MEDIUM"),
        (59, "MEDIUM"),
        (60, "HIGH"),
        (79, "HIGH"),
        (80, "CRITICAL"),
        (100, "CRITICAL"),
    ],
)
def test_risk_level_boundaries(weight: int, expected_level: str) -> None:
    engine = RiskScoringEngine()
    customer_id = uuid.uuid4()
    # Raise category_cap to 100 so single-rule weights up to 100 are not capped at 65
    cfg = RiskScoringConfigData(category_cap=100)

    result = engine.score(
        customer_id=customer_id,
        detection_results=[
            _make_rule_result(customer_id, rule_code="TXN_HIGH_AMOUNT_DEVIATION"),
        ],
        rule_weights={"TXN_HIGH_AMOUNT_DEVIATION": weight},
        config=cfg,
        evaluated_at=FIXED_TS,
    )

    assert result.overall_score == weight
    assert result.risk_level == expected_level


def test_multiple_rules_same_category_diminishing_returns_and_cap() -> None:
    engine = RiskScoringEngine()
    customer_id = uuid.uuid4()
    cfg = RiskScoringConfigData(category_cap=65, diminishing_factor=0.70)

    # 3 rules with weights 40, 30, 20 -> 40*1.0 + 30*0.7 + 20*0.49 = 40 + 21 + 10 = 71 -> capped at 65
    detections = [
        _make_rule_result(customer_id, rule_code="TXN_RULE_C"),
        _make_rule_result(customer_id, rule_code="TXN_RULE_A"),
        _make_rule_result(customer_id, rule_code="TXN_RULE_B"),
        # Duplicate rule_code should be deduplicated
        _make_rule_result(customer_id, rule_code="TXN_RULE_A"),
    ]
    weights = {"TXN_RULE_A": 40, "TXN_RULE_B": 30, "TXN_RULE_C": 20}

    result = engine.score(
        customer_id=customer_id,
        detection_results=detections,
        rule_weights=weights,
        config=cfg,
        evaluated_at=FIXED_TS,
    )

    assert result.contributing_rule_codes == ["TXN_RULE_A", "TXN_RULE_B", "TXN_RULE_C"]
    assert [c.contribution for c in result.rule_contributions] == [40, 21, 10]
    assert result.overall_score == 65
    assert result.risk_level == "HIGH"
    assert "capped from 71" in result.explanation


def test_combined_transaction_and_ato_applies_cross_category_bonus() -> None:
    engine = RiskScoringEngine()
    customer_id = uuid.uuid4()
    cfg = RiskScoringConfigData(cross_category_bonus=15)

    detections = [
        _make_rule_result(customer_id, rule_code="TXN_VELOCITY", rule_category="TRANSACTION"),
        _make_rule_result(
            customer_id, rule_code="ATO_NEW_DEVICE", rule_category="ACCOUNT_TAKEOVER"
        ),
    ]
    weights = {"TXN_VELOCITY": 25, "ATO_NEW_DEVICE": 25}

    result = engine.score(
        customer_id=customer_id,
        detection_results=detections,
        rule_weights=weights,
        config=cfg,
        evaluated_at=FIXED_TS,
    )

    # 25 + 25 + 15 cross_category_bonus = 65 (HIGH)
    assert result.overall_score == 65
    assert result.risk_level == "HIGH"
    assert "Cross-category synergy bonus: +15" in result.explanation


def test_correlation_contribution_and_cap() -> None:
    engine = RiskScoringEngine()
    customer_id = uuid.uuid4()
    cfg = RiskScoringConfigData(
        correlation_bonus_per_pattern=10,
        correlation_bonus_cap=25,
    )

    # 3 distinct matched patterns + 1 duplicate + 1 unmatched -> 3 * 10 = 30 -> capped at 25
    correlations = [
        _StubCorrelation(pattern_code="CORR_SUSPICIOUS_LOGIN_TO_TRANSFER", matched=True),
        _StubCorrelation(pattern_code="CORR_TRANSACTION_FRAUD_PATTERN", matched=True),
        _StubCorrelation(pattern_code="CORR_ATO_ACTIVITY", matched=True),
        _StubCorrelation(pattern_code="CORR_ATO_ACTIVITY", matched=True),
        _StubCorrelation(pattern_code="CORR_UNMATCHED", matched=False),
    ]

    result = engine.score(
        customer_id=customer_id,
        detection_results=[],
        correlation_results=correlations,
        config=cfg,
        evaluated_at=FIXED_TS,
    )

    assert result.correlation_contribution == 25
    assert result.overall_score == 25
    assert result.risk_level == "LOW"
    assert result.matched_correlation_patterns == [
        "CORR_SUSPICIOUS_LOGIN_TO_TRANSFER",
        "CORR_TRANSACTION_FRAUD_PATTERN",
        "CORR_ATO_ACTIVITY",
    ]


def test_score_never_exceeds_100() -> None:
    engine = RiskScoringEngine()
    customer_id = uuid.uuid4()

    detections = [
        _make_rule_result(customer_id, rule_code="TXN_1", rule_category="TRANSACTION"),
        _make_rule_result(customer_id, rule_code="TXN_2", rule_category="TRANSACTION"),
        _make_rule_result(customer_id, rule_code="ATO_1", rule_category="ACCOUNT_TAKEOVER"),
        _make_rule_result(customer_id, rule_code="ATO_2", rule_category="ACCOUNT_TAKEOVER"),
    ]
    weights = {"TXN_1": 60, "TXN_2": 60, "ATO_1": 60, "ATO_2": 60}
    correlations = [
        _StubCorrelation(pattern_code="P1", matched=True),
        _StubCorrelation(pattern_code="P2", matched=True),
        _StubCorrelation(pattern_code="P3", matched=True),
    ]

    result = engine.score(
        customer_id=customer_id,
        detection_results=detections,
        correlation_results=correlations,
        rule_weights=weights,
        evaluated_at=FIXED_TS,
    )

    # 65 + 65 + 15 + 25 = 170 -> clamped to 100
    assert result.overall_score == 100
    assert result.risk_level == "CRITICAL"


def test_rule_weight_overrides_take_precedence() -> None:
    engine = RiskScoringEngine()
    customer_id = uuid.uuid4()
    cfg = RiskScoringConfigData(rule_weight_overrides={"TXN_VELOCITY": 55})

    result = engine.score(
        customer_id=customer_id,
        detection_results=[_make_rule_result(customer_id, rule_code="TXN_VELOCITY")],
        rule_weights={"TXN_VELOCITY": 20},
        config=cfg,
        evaluated_at=FIXED_TS,
    )

    assert result.overall_score == 55
    assert result.risk_level == "MEDIUM"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"low_max": -1},
        {"low_max": 30, "medium_max": 30, "high_max": 79},
        {"low_max": 40, "medium_max": 30, "high_max": 79},
        {"low_max": 29, "medium_max": 79, "high_max": 79},
        {"low_max": 29, "medium_max": 59, "high_max": 100},
        {"diminishing_factor": 0.0},
        {"diminishing_factor": -0.5},
        {"diminishing_factor": 1.1},
        {"category_cap": 0},
        {"category_cap": 101},
        {"cross_category_bonus": -1},
        {"correlation_bonus_per_pattern": -1},
        {"correlation_bonus_cap": -1},
        {"rule_weight_overrides": {"TXN_VELOCITY": -5}},
        {"rule_weight_overrides": {"TXN_VELOCITY": 105}},
    ],
)
def test_invalid_risk_scoring_config_rejected(kwargs: dict) -> None:
    with pytest.raises(ValidationError):
        RiskScoringConfigData(**kwargs)


def test_deterministic_repeated_evaluation() -> None:
    engine = RiskScoringEngine()
    customer_id = uuid.uuid4()
    detections = [
        _make_rule_result(customer_id, rule_code="TXN_VELOCITY", rule_category="TRANSACTION"),
        _make_rule_result(
            customer_id, rule_code="ATO_NEW_DEVICE", rule_category="ACCOUNT_TAKEOVER"
        ),
    ]
    correlations = [_StubCorrelation(pattern_code="CORR_ATO_ACTIVITY", matched=True)]
    weights = {"TXN_VELOCITY": 30, "ATO_NEW_DEVICE": 25}

    first = engine.score(
        customer_id=customer_id,
        detection_results=detections,
        correlation_results=correlations,
        rule_weights=weights,
        evaluated_at=FIXED_TS,
    )
    second = engine.score(
        customer_id=customer_id,
        detection_results=detections,
        correlation_results=correlations,
        rule_weights=weights,
        evaluated_at=FIXED_TS,
    )

    assert first.model_dump() == second.model_dump()
