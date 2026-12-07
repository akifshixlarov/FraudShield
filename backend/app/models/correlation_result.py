"""Correlation Result ORM model for multi-event fraud pattern correlation."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utc_now

if TYPE_CHECKING:
    from app.models.customer import Customer


class CorrelationResult(Base):
    """Persisted multi-event fraud correlation pattern match for a customer."""

    __tablename__ = "correlation_results"
    __table_args__ = (
        Index("ix_correlation_results_customer_id", "customer_id"),
        Index("ix_correlation_results_correlation_timestamp", "correlation_timestamp"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False
    )
    pattern_code: Mapped[str] = mapped_column(String(64), nullable=False)
    pattern_name: Mapped[str] = mapped_column(String(120), nullable=False)
    correlation_fingerprint: Mapped[str] = mapped_column(
        String(128), unique=True, nullable=False
    )
    window_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    matched_rule_codes: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    source_transaction_ids: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    source_login_event_ids: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    source_security_event_ids: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    source_beneficiary_ids: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    evidence: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    correlation_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    customer: Mapped["Customer"] = relationship()
