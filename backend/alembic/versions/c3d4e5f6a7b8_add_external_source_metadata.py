"""Add source_timestamp, retrieved_at, and is_forecast to disaster_monitoring_records.

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-11-30 20:10:00.000000
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c3d4e5f6a7b8"
down_revision: Union[str, None] = "b2c3d4e5f6a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "disaster_monitoring_records",
        sa.Column("source_timestamp", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "disaster_monitoring_records",
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "disaster_monitoring_records",
        sa.Column(
            "is_forecast",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )


def downgrade() -> None:
    op.drop_column("disaster_monitoring_records", "is_forecast")
    op.drop_column("disaster_monitoring_records", "retrieved_at")
    op.drop_column("disaster_monitoring_records", "source_timestamp")
