"""Risk Scoring Config and Risk Assessment ORM models."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, utc_now

if TYPE_CHECKING:
    from app.models.customer import Customer


class RiskScoringConfig(TimestampMixin, Base):
    """Configurable parameters for deterministic customer risk scoring."""

    __tablename__ = "risk_scoring_configs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    config_name: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, default="default"
    )
    low_max: Mapped[int] = mapped_column(Integer, nullable=False, default=29)
    medium_max: Mapped[int] = mapped_column(Integer, nullable=False, default=59)
    high_max: Mapped[int] = mapped_column(Integer, nullable=False, default=79)
    category_cap: Mapped[int] = mapped_column(Integer, nullable=False, default=65)
    diminishing_factor: Mapped[Decimal] = mapped_column(
        Numeric(4, 2), nullable=False, default=Decimal("0.70")
    )
    cross_category_bonus: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    correlation_bonus_per_pattern: Mapped[int] = mapped_column(
        Integer, nullable=False, default=10
    )
    correlation_bonus_cap: Mapped[int] = mapped_column(Integer, nullable=False, default=25)
    rule_weight_overrides: Mapped[dict[str, int]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )


class RiskAssessment(Base):
    """Persisted customer risk assessment snapshot with rule and correlation explainability."""

    __tablename__ = "risk_assessments"
    __table_args__ = (
        CheckConstraint(
            "overall_score >= 0 AND overall_score <= 100",
            name="overall_score_range",
        ),
        CheckConstraint(
            "risk_level IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
            name="valid_risk_level",
        ),
        Index("ix_risk_assessments_customer_id", "customer_id"),
        Index("ix_risk_assessments_evaluated_at", "evaluated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False
    )
    overall_score: Mapped[int] = mapped_column(Integer, nullable=False)
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False)
    contributing_rule_codes: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    rule_contributions: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    correlation_contribution: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    correlation_ids: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    customer: Mapped["Customer"] = relationship()
