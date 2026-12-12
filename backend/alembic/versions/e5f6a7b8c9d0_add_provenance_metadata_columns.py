"""Add provenance, source reference, and verification columns to warehouses and affected_villages.

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-12-11 18:35:00.000000
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e5f6a7b8c9d0"
down_revision: Union[str, None] = "d4e5f6a7b8c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("warehouses", sa.Column("operating_organization", sa.String(length=150), nullable=True))
    op.add_column("warehouses", sa.Column("source_reference", sa.String(length=255), nullable=True))
    op.add_column(
        "warehouses",
        sa.Column("verification_status", sa.String(length=40), nullable=False, server_default="Verified"),
    )
    op.add_column(
        "warehouses",
        sa.Column("data_classification", sa.String(length=60), nullable=False, server_default="Demonstration"),
    )

    op.add_column("affected_villages", sa.Column("historical_disaster_type", sa.String(length=80), nullable=True))
    op.add_column("affected_villages", sa.Column("disaster_period", sa.String(length=100), nullable=True))
    op.add_column("affected_villages", sa.Column("source_reference", sa.String(length=255), nullable=True))
    op.add_column(
        "affected_villages",
        sa.Column("verification_status", sa.String(length=40), nullable=False, server_default="Verified"),
    )
    op.add_column(
        "affected_villages",
        sa.Column("data_classification", sa.String(length=60), nullable=False, server_default="Demonstration"),
    )


def downgrade() -> None:
    op.drop_column("affected_villages", "data_classification")
    op.drop_column("affected_villages", "verification_status")
    op.drop_column("affected_villages", "source_reference")
    op.drop_column("affected_villages", "disaster_period")
    op.drop_column("affected_villages", "historical_disaster_type")

    op.drop_column("warehouses", "data_classification")
    op.drop_column("warehouses", "verification_status")
    op.drop_column("warehouses", "source_reference")
    op.drop_column("warehouses", "operating_organization")
