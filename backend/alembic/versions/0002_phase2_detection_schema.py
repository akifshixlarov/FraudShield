"""Phase 2 detection schema extensions: fraud_rules.parameters and customer_security_events.

Revision ID: 0002_phase2_detection_schema
Revises: 0001_initial_schema
Create Date: 2026-12-06
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_phase2_detection_schema"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "fraud_rules",
        sa.Column(
            "parameters",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )

    op.create_table(
        "customer_security_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("device_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ip_address", sa.String(length=45), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("city", sa.String(length=80), nullable=False),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column("event_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
            name=op.f("fk_customer_security_events_customer_id_customers"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["device_id"],
            ["devices.id"],
            name=op.f("fk_customer_security_events_device_id_devices"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer_security_events")),
    )
    op.create_index(
        "ix_customer_security_events_customer_id",
        "customer_security_events",
        ["customer_id"],
        unique=False,
    )
    op.create_index(
        "ix_customer_security_events_event_timestamp",
        "customer_security_events",
        ["event_timestamp"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_customer_security_events_event_timestamp",
        table_name="customer_security_events",
    )
    op.drop_index(
        "ix_customer_security_events_customer_id",
        table_name="customer_security_events",
    )
    op.drop_table("customer_security_events")
    op.drop_column("fraud_rules", "parameters")
