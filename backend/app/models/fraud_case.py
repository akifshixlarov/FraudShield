"""Phase 4 Fraud Case Management ORM models."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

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

from app.db.base import Base, TimestampMixin, utc_now

if TYPE_CHECKING:
    from app.models.customer import Customer
    from app.models.fraud_alert import FraudAlert
    from app.models.user import User


class FraudCase(TimestampMixin, Base):
    """Fraud investigation case linked to a customer, alerts, and analyst workflow."""

    __tablename__ = "fraud_cases"
    __table_args__ = (
        UniqueConstraint("case_reference", name="uq_fraud_cases_case_reference"),
        CheckConstraint(
            "priority IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
            name="valid_priority",
        ),
        CheckConstraint(
            "status IN ('OPEN', 'IN_PROGRESS', 'PENDING_CUSTOMER', 'ESCALATED', 'RESOLVED', 'CLOSED')",
            name="valid_status",
        ),
        CheckConstraint(
            "resolution_outcome IS NULL OR resolution_outcome IN "
            "('FRAUD_CONFIRMED', 'FALSE_POSITIVE', 'LEGITIMATE_ACTIVITY', "
            "'INSUFFICIENT_EVIDENCE', 'ESCALATED', 'CUSTOMER_UNREACHABLE')",
            name="valid_resolution_outcome",
        ),
        Index("ix_fraud_cases_case_reference", "case_reference"),
        Index("ix_fraud_cases_customer_id", "customer_id"),
        Index("ix_fraud_cases_assigned_analyst_id", "assigned_analyst_id"),
        Index("ix_fraud_cases_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_reference: Mapped[str] = mapped_column(String(40), nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False
    )
    primary_alert_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fraud_alerts.id", ondelete="SET NULL"), nullable=True
    )
    assigned_analyst_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="OPEN")
    resolution_outcome: Mapped[str | None] = mapped_column(String(32), nullable=True)
    resolution_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    customer: Mapped["Customer"] = relationship()
    primary_alert: Mapped["FraudAlert | None"] = relationship(foreign_keys=[primary_alert_id])
    assigned_analyst: Mapped["User | None"] = relationship(foreign_keys=[assigned_analyst_id])
    creator: Mapped["User | None"] = relationship(foreign_keys=[created_by])
    resolver: Mapped["User | None"] = relationship(foreign_keys=[resolved_by])
    alert_links: Mapped[list["CaseAlertLink"]] = relationship(
        back_populates="case", cascade="all, delete-orphan"
    )
    assignment_history: Mapped[list["CaseAssignmentHistory"]] = relationship(
        back_populates="case", cascade="all, delete-orphan"
    )
    notes: Mapped[list["InvestigationNote"]] = relationship(
        back_populates="case", cascade="all, delete-orphan"
    )
    evidence_items: Mapped[list["CaseEvidence"]] = relationship(
        back_populates="case", cascade="all, delete-orphan"
    )
    verifications: Mapped[list["CustomerVerification"]] = relationship(
        back_populates="case", cascade="all, delete-orphan"
    )
    activities: Mapped[list["CaseActivity"]] = relationship(
        back_populates="case", cascade="all, delete-orphan"
    )


class CaseAlertLink(Base):
    """Association linking a fraud alert to at most one fraud case."""

    __tablename__ = "case_alert_links"
    __table_args__ = (
        UniqueConstraint("alert_id", name="uq_case_alert_links_alert_id"),
        Index("ix_case_alert_links_case_id", "case_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fraud_cases.id", ondelete="CASCADE"), nullable=False
    )
    alert_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fraud_alerts.id", ondelete="CASCADE"), nullable=False
    )
    linked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    case: Mapped["FraudCase"] = relationship(back_populates="alert_links")
    alert: Mapped["FraudAlert"] = relationship()


class CaseAssignmentHistory(Base):
    """Audit trail of analyst assignments and reassignments for a fraud case."""

    __tablename__ = "case_assignment_history"
    __table_args__ = (
        Index("ix_case_assignment_history_case_id", "case_id"),
        Index("ix_case_assignment_history_assigned_at", "assigned_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fraud_cases.id", ondelete="CASCADE"), nullable=False
    )
    previous_analyst_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    assigned_analyst_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    case: Mapped["FraudCase"] = relationship(back_populates="assignment_history")
    previous_analyst: Mapped["User | None"] = relationship(foreign_keys=[previous_analyst_id])
    assigned_analyst: Mapped["User | None"] = relationship(foreign_keys=[assigned_analyst_id])
    assigner: Mapped["User | None"] = relationship(foreign_keys=[assigned_by])


class InvestigationNote(Base):
    """Categorized analyst investigation note attached to a fraud case."""

    __tablename__ = "investigation_notes"
    __table_args__ = (
        CheckConstraint(
            "category IN ('INITIAL_REVIEW', 'TRANSACTION_REVIEW', 'ACCOUNT_SECURITY_REVIEW', "
            "'CUSTOMER_CONTACT', 'EVIDENCE_REVIEW', 'ESCALATION', 'FINAL_DECISION')",
            name="valid_category",
        ),
        Index("ix_investigation_notes_case_id", "case_id"),
        Index("ix_investigation_notes_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fraud_cases.id", ondelete="CASCADE"), nullable=False
    )
    author_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    case: Mapped["FraudCase"] = relationship(back_populates="notes")
    author: Mapped["User | None"] = relationship(foreign_keys=[author_id])


class CaseEvidence(Base):
    """Pinned forensic evidence reference attached to a fraud case."""

    __tablename__ = "case_evidence"
    __table_args__ = (
        CheckConstraint(
            "evidence_type IN ('TRANSACTION', 'LOGIN_EVENT', 'DETECTION_RESULT', "
            "'CORRELATION_RESULT', 'ALERT', 'SECURITY_EVENT')",
            name="valid_evidence_type",
        ),
        Index("ix_case_evidence_case_id", "case_id"),
        Index("ix_case_evidence_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fraud_cases.id", ondelete="CASCADE"), nullable=False
    )
    added_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    evidence_type: Mapped[str] = mapped_column(String(32), nullable=False)
    reference_id: Mapped[str] = mapped_column(String(64), nullable=False)
    summary: Mapped[str] = mapped_column(String(300), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    case: Mapped["FraudCase"] = relationship(back_populates="evidence_items")
    added_by_user: Mapped["User | None"] = relationship(foreign_keys=[added_by])


class CustomerVerification(Base):
    """Simulated customer outreach and verification record for a fraud case."""

    __tablename__ = "customer_verifications"
    __table_args__ = (
        CheckConstraint(
            "verification_method IN ('SIMULATED_PHONE_CALL', 'SIMULATED_EMAIL', "
            "'SIMULATED_IN_APP_CONFIRMATION')",
            name="valid_verification_method",
        ),
        CheckConstraint(
            "verification_status IN ('PENDING', 'COMPLETED')",
            name="valid_verification_status",
        ),
        CheckConstraint(
            "outcome IN ('PENDING', 'CONFIRMED_LEGITIMATE', 'CONFIRMED_FRAUD', "
            "'CUSTOMER_UNREACHABLE', 'INCONCLUSIVE')",
            name="valid_outcome",
        ),
        Index("ix_customer_verifications_case_id", "case_id"),
        Index("ix_customer_verifications_customer_id", "customer_id"),
        Index("ix_customer_verifications_initiated_at", "initiated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fraud_cases.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False
    )
    initiated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verification_method: Mapped[str] = mapped_column(String(40), nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="PENDING"
    )
    outcome: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    analyst_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    initiated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    case: Mapped["FraudCase"] = relationship(back_populates="verifications")
    customer: Mapped["Customer"] = relationship()
    initiator: Mapped["User | None"] = relationship(foreign_keys=[initiated_by])


class CaseActivity(Base):
    """Immutable timeline activity log entry for a fraud case."""

    __tablename__ = "case_activities"
    __table_args__ = (
        Index("ix_case_activities_case_id", "case_id"),
        Index("ix_case_activities_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fraud_cases.id", ondelete="CASCADE"), nullable=False
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    activity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    case: Mapped["FraudCase"] = relationship(back_populates="activities")
    actor: Mapped["User | None"] = relationship(foreign_keys=[actor_id])
