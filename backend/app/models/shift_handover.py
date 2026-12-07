"""Phase 6 Shift Handover ORM models."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utc_now

if TYPE_CHECKING:
    from app.models.fraud_alert import FraudAlert
    from app.models.fraud_case import FraudCase
    from app.models.user import User


class ShiftHandover(Base):
    """Structured analyst shift handover record with linked alerts, cases, and notes."""

    __tablename__ = "shift_handovers"
    __table_args__ = (
        UniqueConstraint(
            "handover_reference", name="uq_shift_handovers_handover_reference"
        ),
        CheckConstraint("shift_end > shift_start", name="shift_window_valid"),
        Index("ix_shift_handovers_handover_reference", "handover_reference"),
        Index("ix_shift_handovers_outgoing_analyst_id", "outgoing_analyst_id"),
        Index("ix_shift_handovers_incoming_analyst_id", "incoming_analyst_id"),
        Index("ix_shift_handovers_shift_end", "shift_end"),
        Index("ix_shift_handovers_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    handover_reference: Mapped[str] = mapped_column(String(40), nullable=False)
    outgoing_analyst_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    incoming_analyst_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    shift_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    shift_end: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    critical_incidents_summary: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    outstanding_actions: Mapped[str | None] = mapped_column(Text, nullable=True)
    important_note_ids: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    outgoing_analyst: Mapped["User"] = relationship(
        foreign_keys=[outgoing_analyst_id]
    )
    incoming_analyst: Mapped["User | None"] = relationship(
        foreign_keys=[incoming_analyst_id]
    )
    alerts: Mapped[list["HandoverAlert"]] = relationship(
        back_populates="handover", cascade="all, delete-orphan"
    )
    cases: Mapped[list["HandoverCase"]] = relationship(
        back_populates="handover", cascade="all, delete-orphan"
    )


class HandoverAlert(Base):
    """Association linking a shift handover to an unresolved or critical fraud alert."""

    __tablename__ = "handover_alerts"
    __table_args__ = (
        UniqueConstraint("handover_id", "alert_id", name="uq_handover_alerts_pair"),
        Index("ix_handover_alerts_handover_id", "handover_id"),
        Index("ix_handover_alerts_alert_id", "alert_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    handover_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("shift_handovers.id", ondelete="CASCADE"),
        nullable=False,
    )
    alert_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("fraud_alerts.id", ondelete="CASCADE"),
        nullable=False,
    )

    handover: Mapped["ShiftHandover"] = relationship(back_populates="alerts")
    alert: Mapped["FraudAlert"] = relationship()


class HandoverCase(Base):
    """Association linking a shift handover to an active or escalated fraud case."""

    __tablename__ = "handover_cases"
    __table_args__ = (
        UniqueConstraint("handover_id", "case_id", name="uq_handover_cases_pair"),
        Index("ix_handover_cases_handover_id", "handover_id"),
        Index("ix_handover_cases_case_id", "case_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    handover_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("shift_handovers.id", ondelete="CASCADE"),
        nullable=False,
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("fraud_cases.id", ondelete="CASCADE"),
        nullable=False,
    )

    handover: Mapped["ShiftHandover"] = relationship(back_populates="cases")
    case: Mapped["FraudCase"] = relationship()
