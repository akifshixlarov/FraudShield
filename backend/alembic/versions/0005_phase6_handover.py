"""Phase 6 shift handover and linked alerts/cases schema.

Revision ID: 0005_phase6_handover
Revises: 0004_phase4_case_management
Create Date: 2026-12-06
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_phase6_handover"
down_revision: Union[str, None] = "0004_phase4_case_management"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "shift_handovers",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("handover_reference", sa.String(length=40), nullable=False),
        sa.Column("outgoing_analyst_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("incoming_analyst_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("shift_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("shift_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("critical_incidents_summary", sa.Text(), nullable=True),
        sa.Column("outstanding_actions", sa.Text(), nullable=True),
        sa.Column(
            "important_note_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "shift_end > shift_start",
            name=op.f("ck_shift_handovers_shift_window_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["incoming_analyst_id"],
            ["users.id"],
            name=op.f("fk_shift_handovers_incoming_analyst_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["outgoing_analyst_id"],
            ["users.id"],
            name=op.f("fk_shift_handovers_outgoing_analyst_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shift_handovers")),
        sa.UniqueConstraint(
            "handover_reference",
            name=op.f("uq_shift_handovers_handover_reference"),
        ),
    )
    op.create_index(
        "ix_shift_handovers_handover_reference",
        "shift_handovers",
        ["handover_reference"],
        unique=False,
    )
    op.create_index(
        "ix_shift_handovers_outgoing_analyst_id",
        "shift_handovers",
        ["outgoing_analyst_id"],
        unique=False,
    )
    op.create_index(
        "ix_shift_handovers_incoming_analyst_id",
        "shift_handovers",
        ["incoming_analyst_id"],
        unique=False,
    )
    op.create_index(
        "ix_shift_handovers_shift_end",
        "shift_handovers",
        ["shift_end"],
        unique=False,
    )
    op.create_index(
        "ix_shift_handovers_created_at",
        "shift_handovers",
        ["created_at"],
        unique=False,
    )

    op.create_table(
        "handover_alerts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("handover_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("alert_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["alert_id"],
            ["fraud_alerts.id"],
            name=op.f("fk_handover_alerts_alert_id_fraud_alerts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["handover_id"],
            ["shift_handovers.id"],
            name=op.f("fk_handover_alerts_handover_id_shift_handovers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_handover_alerts")),
        sa.UniqueConstraint(
            "handover_id",
            "alert_id",
            name=op.f("uq_handover_alerts_pair"),
        ),
    )
    op.create_index(
        "ix_handover_alerts_handover_id",
        "handover_alerts",
        ["handover_id"],
        unique=False,
    )
    op.create_index(
        "ix_handover_alerts_alert_id",
        "handover_alerts",
        ["alert_id"],
        unique=False,
    )

    op.create_table(
        "handover_cases",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("handover_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["fraud_cases.id"],
            name=op.f("fk_handover_cases_case_id_fraud_cases"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["handover_id"],
            ["shift_handovers.id"],
            name=op.f("fk_handover_cases_handover_id_shift_handovers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_handover_cases")),
        sa.UniqueConstraint(
            "handover_id",
            "case_id",
            name=op.f("uq_handover_cases_pair"),
        ),
    )
    op.create_index(
        "ix_handover_cases_handover_id",
        "handover_cases",
        ["handover_id"],
        unique=False,
    )
    op.create_index(
        "ix_handover_cases_case_id",
        "handover_cases",
        ["case_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_handover_cases_case_id", table_name="handover_cases")
    op.drop_index("ix_handover_cases_handover_id", table_name="handover_cases")
    op.drop_table("handover_cases")

    op.drop_index("ix_handover_alerts_alert_id", table_name="handover_alerts")
    op.drop_index("ix_handover_alerts_handover_id", table_name="handover_alerts")
    op.drop_table("handover_alerts")

    op.drop_index("ix_shift_handovers_created_at", table_name="shift_handovers")
    op.drop_index("ix_shift_handovers_shift_end", table_name="shift_handovers")
    op.drop_index("ix_shift_handovers_incoming_analyst_id", table_name="shift_handovers")
    op.drop_index("ix_shift_handovers_outgoing_analyst_id", table_name="shift_handovers")
    op.drop_index("ix_shift_handovers_handover_reference", table_name="shift_handovers")
    op.drop_table("shift_handovers")
