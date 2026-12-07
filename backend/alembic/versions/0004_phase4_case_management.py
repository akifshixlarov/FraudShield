"""Phase 4 fraud case management, investigation notes, evidence, and verifications schema.

Revision ID: 0004_phase4_case_management
Revises: 0003_phase3_risk_correlation_alerts
Create Date: 2026-12-06
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_phase4_case_management"
down_revision: Union[str, None] = "0003_phase3_risk_alerts"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "fraud_cases",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_reference", sa.String(length=40), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("primary_alert_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("assigned_analyst_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("resolution_outcome", sa.String(length=32), nullable=True),
        sa.Column("resolution_explanation", sa.Text(), nullable=True),
        sa.Column("resolved_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "priority IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
            name=op.f("ck_fraud_cases_valid_priority"),
        ),
        sa.CheckConstraint(
            "status IN ('OPEN', 'IN_PROGRESS', 'PENDING_CUSTOMER', 'ESCALATED', 'RESOLVED', 'CLOSED')",
            name=op.f("ck_fraud_cases_valid_status"),
        ),
        sa.CheckConstraint(
            "resolution_outcome IS NULL OR resolution_outcome IN "
            "('FRAUD_CONFIRMED', 'FALSE_POSITIVE', 'LEGITIMATE_ACTIVITY', "
            "'INSUFFICIENT_EVIDENCE', 'ESCALATED', 'CUSTOMER_UNREACHABLE')",
            name=op.f("ck_fraud_cases_valid_resolution_outcome"),
        ),
        sa.ForeignKeyConstraint(
            ["assigned_analyst_id"],
            ["users.id"],
            name=op.f("fk_fraud_cases_assigned_analyst_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_fraud_cases_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_fraud_cases_customer_id_customers"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["primary_alert_id"],
            ["fraud_alerts.id"],
            name=op.f("fk_fraud_cases_primary_alert_id_fraud_alerts"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["resolved_by"],
            ["users.id"],
            name=op.f("fk_fraud_cases_resolved_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fraud_cases")),
        sa.UniqueConstraint("case_reference", name=op.f("uq_fraud_cases_case_reference")),
    )
    op.create_index(
        "ix_fraud_cases_case_reference",
        "fraud_cases",
        ["case_reference"],
        unique=False,
    )
    op.create_index(
        "ix_fraud_cases_customer_id",
        "fraud_cases",
        ["customer_id"],
        unique=False,
    )
    op.create_index(
        "ix_fraud_cases_assigned_analyst_id",
        "fraud_cases",
        ["assigned_analyst_id"],
        unique=False,
    )
    op.create_index(
        "ix_fraud_cases_status",
        "fraud_cases",
        ["status"],
        unique=False,
    )

    op.create_table(
        "case_alert_links",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("alert_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("linked_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["alert_id"],
            ["fraud_alerts.id"],
            name=op.f("fk_case_alert_links_alert_id_fraud_alerts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["fraud_cases.id"],
            name=op.f("fk_case_alert_links_case_id_fraud_cases"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_case_alert_links")),
        sa.UniqueConstraint("alert_id", name=op.f("uq_case_alert_links_alert_id")),
    )
    op.create_index(
        "ix_case_alert_links_case_id",
        "case_alert_links",
        ["case_id"],
        unique=False,
    )

    op.create_table(
        "case_assignment_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("previous_analyst_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("assigned_analyst_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("assigned_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["assigned_analyst_id"],
            ["users.id"],
            name=op.f("fk_case_assignment_history_assigned_analyst_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["assigned_by"],
            ["users.id"],
            name=op.f("fk_case_assignment_history_assigned_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["fraud_cases.id"],
            name=op.f("fk_case_assignment_history_case_id_fraud_cases"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["previous_analyst_id"],
            ["users.id"],
            name=op.f("fk_case_assignment_history_previous_analyst_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_case_assignment_history")),
    )
    op.create_index(
        "ix_case_assignment_history_case_id",
        "case_assignment_history",
        ["case_id"],
        unique=False,
    )
    op.create_index(
        "ix_case_assignment_history_assigned_at",
        "case_assignment_history",
        ["assigned_at"],
        unique=False,
    )

    op.create_table(
        "investigation_notes",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("author_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "category IN ('INITIAL_REVIEW', 'TRANSACTION_REVIEW', 'ACCOUNT_SECURITY_REVIEW', "
            "'CUSTOMER_CONTACT', 'EVIDENCE_REVIEW', 'ESCALATION', 'FINAL_DECISION')",
            name=op.f("ck_investigation_notes_valid_category"),
        ),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["users.id"],
            name=op.f("fk_investigation_notes_author_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["fraud_cases.id"],
            name=op.f("fk_investigation_notes_case_id_fraud_cases"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_investigation_notes")),
    )
    op.create_index(
        "ix_investigation_notes_case_id",
        "investigation_notes",
        ["case_id"],
        unique=False,
    )
    op.create_index(
        "ix_investigation_notes_created_at",
        "investigation_notes",
        ["created_at"],
        unique=False,
    )

    op.create_table(
        "case_evidence",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("added_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("evidence_type", sa.String(length=32), nullable=False),
        sa.Column("reference_id", sa.String(length=64), nullable=False),
        sa.Column("summary", sa.String(length=300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "evidence_type IN ('TRANSACTION', 'LOGIN_EVENT', 'DETECTION_RESULT', "
            "'CORRELATION_RESULT', 'ALERT', 'SECURITY_EVENT')",
            name=op.f("ck_case_evidence_valid_evidence_type"),
        ),
        sa.ForeignKeyConstraint(
            ["added_by"],
            ["users.id"],
            name=op.f("fk_case_evidence_added_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["fraud_cases.id"],
            name=op.f("fk_case_evidence_case_id_fraud_cases"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_case_evidence")),
    )
    op.create_index(
        "ix_case_evidence_case_id",
        "case_evidence",
        ["case_id"],
        unique=False,
    )
    op.create_index(
        "ix_case_evidence_created_at",
        "case_evidence",
        ["created_at"],
        unique=False,
    )

    op.create_table(
        "customer_verifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("initiated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("verification_method", sa.String(length=40), nullable=False),
        sa.Column("verification_status", sa.String(length=24), nullable=False),
        sa.Column("outcome", sa.String(length=32), nullable=False),
        sa.Column("analyst_notes", sa.Text(), nullable=True),
        sa.Column("initiated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "verification_method IN ('SIMULATED_PHONE_CALL', 'SIMULATED_EMAIL', "
            "'SIMULATED_IN_APP_CONFIRMATION')",
            name=op.f("ck_customer_verifications_valid_verification_method"),
        ),
        sa.CheckConstraint(
            "verification_status IN ('PENDING', 'COMPLETED')",
            name=op.f("ck_customer_verifications_valid_verification_status"),
        ),
        sa.CheckConstraint(
            "outcome IN ('PENDING', 'CONFIRMED_LEGITIMATE', 'CONFIRMED_FRAUD', "
            "'CUSTOMER_UNREACHABLE', 'INCONCLUSIVE')",
            name=op.f("ck_customer_verifications_valid_outcome"),
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["fraud_cases.id"],
            name=op.f("fk_customer_verifications_case_id_fraud_cases"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_customer_verifications_customer_id_customers"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["initiated_by"],
            ["users.id"],
            name=op.f("fk_customer_verifications_initiated_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer_verifications")),
    )
    op.create_index(
        "ix_customer_verifications_case_id",
        "customer_verifications",
        ["case_id"],
        unique=False,
    )
    op.create_index(
        "ix_customer_verifications_customer_id",
        "customer_verifications",
        ["customer_id"],
        unique=False,
    )
    op.create_index(
        "ix_customer_verifications_initiated_at",
        "customer_verifications",
        ["initiated_at"],
        unique=False,
    )

    op.create_table(
        "case_activities",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("activity_type", sa.String(length=40), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_case_activities_actor_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["fraud_cases.id"],
            name=op.f("fk_case_activities_case_id_fraud_cases"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_case_activities")),
    )
    op.create_index(
        "ix_case_activities_case_id",
        "case_activities",
        ["case_id"],
        unique=False,
    )
    op.create_index(
        "ix_case_activities_created_at",
        "case_activities",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_case_activities_created_at", table_name="case_activities")
    op.drop_index("ix_case_activities_case_id", table_name="case_activities")
    op.drop_table("case_activities")

    op.drop_index(
        "ix_customer_verifications_initiated_at",
        table_name="customer_verifications",
    )
    op.drop_index(
        "ix_customer_verifications_customer_id",
        table_name="customer_verifications",
    )
    op.drop_index(
        "ix_customer_verifications_case_id",
        table_name="customer_verifications",
    )
    op.drop_table("customer_verifications")

    op.drop_index("ix_case_evidence_created_at", table_name="case_evidence")
    op.drop_index("ix_case_evidence_case_id", table_name="case_evidence")
    op.drop_table("case_evidence")

    op.drop_index("ix_investigation_notes_created_at", table_name="investigation_notes")
    op.drop_index("ix_investigation_notes_case_id", table_name="investigation_notes")
    op.drop_table("investigation_notes")

    op.drop_index(
        "ix_case_assignment_history_assigned_at",
        table_name="case_assignment_history",
    )
    op.drop_index(
        "ix_case_assignment_history_case_id",
        table_name="case_assignment_history",
    )
    op.drop_table("case_assignment_history")

    op.drop_index("ix_case_alert_links_case_id", table_name="case_alert_links")
    op.drop_table("case_alert_links")

    op.drop_index("ix_fraud_cases_status", table_name="fraud_cases")
    op.drop_index("ix_fraud_cases_assigned_analyst_id", table_name="fraud_cases")
    op.drop_index("ix_fraud_cases_customer_id", table_name="fraud_cases")
    op.drop_index("ix_fraud_cases_case_reference", table_name="fraud_cases")
    op.drop_table("fraud_cases")
