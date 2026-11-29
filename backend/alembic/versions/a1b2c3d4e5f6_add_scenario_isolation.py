"""Add scenario_id isolation across all core and optimization tables.

Revision ID: a1b2c3d4e5f6
Revises: 6d0ef1a73757
Create Date: 2026-11-27 19:45:00.000000
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, None] = "6d0ef1a73757"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


TABLES = [
    "warehouses",
    "affected_villages",
    "relief_supplies",
    "warehouse_inventories",
    "village_demands",
    "transportation_costs",
    "optimization_runs",
]


def upgrade() -> None:
    # 1. Add scenario_id column and index to all core & optimization tables
    for table in TABLES:
        op.add_column(
            table,
            sa.Column(
                "scenario_id",
                sa.String(length=64),
                nullable=False,
                server_default="original",
            ),
        )
        op.create_index(f"ix_{table}_scenario_id", table, ["scenario_id"])

    # 2. Update relief_supplies uniqueness from global (name) to per-scenario (scenario_id, name)
    op.drop_index("ix_relief_supplies_name", table_name="relief_supplies")
    op.create_index("ix_relief_supplies_name", "relief_supplies", ["name"], unique=False)
    op.create_unique_constraint(
        "uq_supply_scenario_name", "relief_supplies", ["scenario_id", "name"]
    )

    # 3. Safely partition any previously seeded Odisha/Kerala demo entities out of 'original'
    # without touching any of the original project warehouses, villages, inventories, demands, or 42 routes.
    op.execute(
        """
        UPDATE warehouses
        SET scenario_id = 'odisha_cyclone'
        WHERE name IN ('Bhubaneswar State Relief Depot', 'Cuttack Logistics Hub');
        """
    )
    op.execute(
        """
        UPDATE affected_villages
        SET scenario_id = 'odisha_cyclone'
        WHERE name IN ('Puri Coastal Settlement', 'Jagatsinghpur Inundation Ward', 'Kendrapara Tidal Zone');
        """
    )
    op.execute(
        """
        UPDATE warehouses
        SET scenario_id = 'kerala_landslide'
        WHERE name IN ('Kozhikode Coastal Base [DEMO]', 'Kalpetta Mountain Camp [DEMO]');
        """
    )
    op.execute(
        """
        UPDATE affected_villages
        SET scenario_id = 'kerala_landslide'
        WHERE name IN ('Meppadi Relief Ward [DEMO]', 'Chooralmala Hamlet [DEMO]', 'Mundakkai High Ground [DEMO]');
        """
    )

    # Propagate scenario_id to inventories and demands based on their parent warehouse / village
    op.execute(
        """
        UPDATE warehouse_inventories wi
        SET scenario_id = w.scenario_id
        FROM warehouses w
        WHERE wi.warehouse_id = w.id AND w.scenario_id != 'original';
        """
    )
    op.execute(
        """
        UPDATE village_demands vd
        SET scenario_id = v.scenario_id
        FROM affected_villages v
        WHERE vd.village_id = v.id AND v.scenario_id != 'original';
        """
    )

    # Remove invalid cross-scenario transportation_costs generated before scenario isolation
    op.execute(
        """
        DELETE FROM transportation_costs tc
        USING warehouses w, affected_villages v
        WHERE tc.warehouse_id = w.id
          AND tc.village_id = v.id
          AND w.scenario_id != v.scenario_id;
        """
    )

    # Propagate scenario_id to matching transportation_costs
    op.execute(
        """
        UPDATE transportation_costs tc
        SET scenario_id = w.scenario_id
        FROM warehouses w
        WHERE tc.warehouse_id = w.id AND w.scenario_id != 'original';
        """
    )

    # Partition Odisha & Kerala optimization runs if present
    op.execute(
        """
        UPDATE optimization_runs
        SET scenario_id = 'odisha_cyclone'
        WHERE scenario_name LIKE 'Odisha Coastal Cyclone%';
        """
    )
    op.execute(
        """
        UPDATE optimization_runs
        SET scenario_id = 'kerala_landslide'
        WHERE scenario_name LIKE 'Kerala Wayanad%';
        """
    )


def downgrade() -> None:
    op.drop_constraint("uq_supply_scenario_name", "relief_supplies", type_="unique")
    op.drop_index("ix_relief_supplies_name", table_name="relief_supplies")
    op.create_index("ix_relief_supplies_name", "relief_supplies", ["name"], unique=True)

    for table in reversed(TABLES):
        op.drop_index(f"ix_{table}_scenario_id", table_name=table)
        op.drop_column(table, "scenario_id")
