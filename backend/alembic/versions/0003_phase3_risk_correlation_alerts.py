"""Phase 3 risk scoring, correlation results, and fraud alerts schema.

Revision ID: 0003_phase3_risk_correlation_alerts
Revises: 0002_phase2_detection_schema
Create Date: 2026-12-06
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_phase3_risk_alerts"
down_revision: Union[str, None] = "0002_phase2_detection_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "correlation_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pattern_code", sa.String(length=64), nullable=False),
        sa.Column("pattern_name", sa.String(length=120), nullable=False),
        sa.Column("correlation_fingerprint", sa.String(length=128), nullable=False),
        sa.Column("window_minutes", sa.Integer(), nullable=False),
        sa.Column("matched_rule_codes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "source_transaction_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "source_login_event_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "source_security_event_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "source_beneficiary_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "evidence",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("correlation_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_correlation_results_customer_id_customers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_correlation_results")),
        sa.UniqueConstraint(
            "correlation_fingerprint",
            name=op.f("uq_correlation_results_correlation_fingerprint"),
        ),
    )
    op.create_index(
        "ix_correlation_results_customer_id",
        "correlation_results",
        ["customer_id"],
        unique=False,
    )
    op.create_index(
        "ix_correlation_results_correlation_timestamp",
        "correlation_results",
        ["correlation_timestamp"],
        unique=False,
    )

    op.create_table(
        "risk_scoring_configs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("config_name", sa.String(length=64), nullable=False),
        sa.Column("low_max", sa.Integer(), nullable=False),
        sa.Column("medium_max", sa.Integer(), nullable=False),
        sa.Column("high_max", sa.Integer(), nullable=False),
        sa.Column("category_cap", sa.Integer(), nullable=False),
        sa.Column("diminishing_factor", sa.Numeric(precision=4, scale=2), nullable=False),
        sa.Column("cross_category_bonus", sa.Integer(), nullable=False),
        sa.Column("correlation_bonus_per_pattern", sa.Integer(), nullable=False),
        sa.Column("correlation_bonus_cap", sa.Integer(), nullable=False),
        sa.Column(
            "rule_weight_overrides",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_risk_scoring_configs")),
        sa.UniqueConstraint("config_name", name=op.f("uq_risk_scoring_configs_config_name")),
    )

    op.create_table(
        "risk_assessments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("overall_score", sa.Integer(), nullable=False),
        sa.Column("risk_level", sa.String(length=16), nullable=False),
        sa.Column(
            "contributing_rule_codes",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "rule_contributions",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("correlation_contribution", sa.Integer(), nullable=False),
        sa.Column(
            "correlation_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "overall_score >= 0 AND overall_score <= 100",
            name=op.f("ck_risk_assessments_overall_score_range"),
        ),
        sa.CheckConstraint(
            "risk_level IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
            name=op.f("ck_risk_assessments_valid_risk_level"),
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_risk_assessments_customer_id_customers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_risk_assessments")),
    )
    op.create_index(
        "ix_risk_assessments_customer_id",
        "risk_assessments",
        ["customer_id"],
        unique=False,
    )
    op.create_index(
        "ix_risk_assessments_evaluated_at",
        "risk_assessments",
        ["evaluated_at"],
        unique=False,
    )

    op.create_table(
        "fraud_alerts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("risk_assessment_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("correlation_result_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("dedup_key", sa.String(length=128), nullable=False),
        sa.Column(
            "related_transaction_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "related_rule_codes",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("risk_score", sa.Integer(), nullable=False),
        sa.Column("risk_level", sa.String(length=16), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "evidence",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("acknowledged_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "risk_score >= 0 AND risk_score <= 100",
            name=op.f("ck_fraud_alerts_risk_score_range"),
        ),
        sa.CheckConstraint(
            "risk_level IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
            name=op.f("ck_fraud_alerts_valid_risk_level"),
        ),
        sa.CheckConstraint(
            "priority IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
            name=op.f("ck_fraud_alerts_valid_priority"),
        ),
        sa.CheckConstraint(
            "status IN ('NEW', 'ACKNOWLEDGED', 'RESOLVED')",
            name=op.f("ck_fraud_alerts_valid_status"),
        ),
        sa.ForeignKeyConstraint(
            ["acknowledged_by"],
            ["users.id"],
            name=op.f("fk_fraud_alerts_acknowledged_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["correlation_result_id"],
            ["correlation_results.id"],
            name=op.f("fk_fraud_alerts_correlation_result_id_correlation_results"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_fraud_alerts_customer_id_customers"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["resolved_by"],
            ["users.id"],
            name=op.f("fk_fraud_alerts_resolved_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["risk_assessment_id"],
            ["risk_assessments.id"],
            name=op.f("fk_fraud_alerts_risk_assessment_id_risk_assessments"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fraud_alerts")),
    )
    op.create_index(
        "ix_fraud_alerts_customer_id",
        "fraud_alerts",
        ["customer_id"],
        unique=False,
    )
    op.create_index(
        "ix_fraud_alerts_dedup_key",
        "fraud_alerts",
        ["dedup_key"],
        unique=False,
    )
    op.create_index(
        "ix_fraud_alerts_status",
        "fraud_alerts",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_fraud_alerts_status", table_name="fraud_alerts")
    op.drop_index("ix_fraud_alerts_dedup_key", table_name="fraud_alerts")
    op.drop_index("ix_fraud_alerts_customer_id", table_name="fraud_alerts")
    op.drop_table("fraud_alerts")

    op.drop_index("ix_risk_assessments_evaluated_at", table_name="risk_assessments")
    op.drop_index("ix_risk_assessments_customer_id", table_name="risk_assessments")
    op.drop_table("risk_assessments")

    op.drop_table("risk_scoring_configs")

    op.drop_index(
        "ix_correlation_results_correlation_timestamp",
        table_name="correlation_results",
    )
    op.drop_index("ix_correlation_results_customer_id", table_name="correlation_results")
    op.drop_table("correlation_results")
