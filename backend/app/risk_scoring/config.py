"""Database configuration loader and saver for deterministic risk scoring."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.risk_assessment import RiskScoringConfig
from app.risk_scoring.schemas import RiskScoringConfigData

DEFAULT_CONFIG_NAME = "default"


def load_scoring_config(db: Session) -> RiskScoringConfigData:
    """Load the 'default' RiskScoringConfig row or return validated default settings."""
    stmt = select(RiskScoringConfig).where(
        RiskScoringConfig.config_name == DEFAULT_CONFIG_NAME
    )
    row = db.scalar(stmt)
    if row is None:
        return RiskScoringConfigData()

    return RiskScoringConfigData(
        low_max=row.low_max,
        medium_max=row.medium_max,
        high_max=row.high_max,
        category_cap=row.category_cap,
        diminishing_factor=float(row.diminishing_factor),
        cross_category_bonus=row.cross_category_bonus,
        correlation_bonus_per_pattern=row.correlation_bonus_per_pattern,
        correlation_bonus_cap=row.correlation_bonus_cap,
        rule_weight_overrides=dict(row.rule_weight_overrides or {}),
    )


def save_scoring_config(
    db: Session, payload: RiskScoringConfigData
) -> RiskScoringConfig:
    """Upsert the 'default' RiskScoringConfig row with validated configuration values."""
    stmt = select(RiskScoringConfig).where(
        RiskScoringConfig.config_name == DEFAULT_CONFIG_NAME
    )
    row = db.scalar(stmt)
    if row is None:
        row = RiskScoringConfig(config_name=DEFAULT_CONFIG_NAME)
        db.add(row)

    row.low_max = payload.low_max
    row.medium_max = payload.medium_max
    row.high_max = payload.high_max
    row.category_cap = payload.category_cap
    row.diminishing_factor = Decimal(f"{payload.diminishing_factor:.2f}")
    row.cross_category_bonus = payload.cross_category_bonus
    row.correlation_bonus_per_pattern = payload.correlation_bonus_per_pattern
    row.correlation_bonus_cap = payload.correlation_bonus_cap
    row.rule_weight_overrides = dict(payload.rule_weight_overrides)

    db.commit()
    db.refresh(row)
    return row
