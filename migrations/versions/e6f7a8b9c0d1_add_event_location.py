"""add_event_location

Revision ID: e6f7a8b9c0d1
Revises: d5e6f7a8b9c0
Create Date: 2026-12-15 17:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry

# revision identifiers, used by Alembic.
revision: str = "e6f7a8b9c0d1"
down_revision: str | Sequence[str] | None = "d5e6f7a8b9c0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

LOCATION_TYPE = Geometry(geometry_type="POINT", srid=4326, spatial_index=False)


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.add_column(
        "events",
        sa.Column("location", LOCATION_TYPE, nullable=True),
    )
    op.execute(
        "UPDATE events "
        "SET location = ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)"
    )
    op.alter_column(
        "events",
        "location",
        existing_type=LOCATION_TYPE,
        nullable=False,
    )
    op.create_index(
        "ix_events_location",
        "events",
        ["location"],
        unique=False,
        postgresql_using="gist",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_events_location", table_name="events")
    op.drop_column("events", "location")
