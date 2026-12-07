"""Fraud Rule metadata ORM model (foundation for Phase 2 rule execution)."""

import uuid
from typing import Any

from sqlalchemy import Boolean, CheckConstraint, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class FraudRule(TimestampMixin, Base):
    """Extensible fraud rule configuration metadata (detection logic belongs to Phase 2)."""

    __tablename__ = "fraud_rules"
    __table_args__ = (
        CheckConstraint(
            "default_risk_score >= 0 AND default_risk_score <= 100",
            name="risk_score_range",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    rule_code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    rule_name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    rule_category: Mapped[str] = mapped_column(String(64), nullable=False)
    default_risk_score: Mapped[int] = mapped_column(Integer, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    parameters: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
