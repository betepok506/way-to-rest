"""add_events

Revision ID: d5e6f7a8b9c0
Revises: c4d5e6f7a8b9
Create Date: 2026-12-15 15:30:00.000000

"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d5e6f7a8b9c0"
down_revision: str | Sequence[str] | None = "c4d5e6f7a8b9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SPORT_TYPES: tuple[tuple[str, str], ...] = (
    ("ATHLETICS", "Лёгкая атлетика и бег"),
    ("CYCLING", "Велоспорт и велопрогулки"),
    ("WALKING", "Пешие прогулки"),
    ("NORDIC_WALKING", "Скандинавская ходьба"),
    ("SKIING", "Лыжный спорт"),
    ("SWIMMING", "Плавание"),
    ("SKATING", "Коньки и конькобежный спорт"),
    ("ROWING", "Гребля"),
    ("HIKING", "Туризм и походы"),
    ("CLIMBING", "Скалолазание"),
    ("STRENGTH", "Силовые тренировки"),
    ("WORKOUT", "Воркаут"),
    ("YOGA", "Йога и растяжка"),
    ("MARTIAL_ARTS", "Единоборства"),
    ("TEAM_SPORTS", "Командные игры"),
    ("RACKET_SPORTS", "Ракеточные виды спорта"),
    ("FITNESS", "Фитнес и танцы"),
    ("TRIATHLON", "Триатлон"),
    ("EQUESTRIAN", "Конный спорт"),
    ("SAILING", "Парусный спорт"),
    ("ORIENTEERING", "Спортивное ориентирование"),
    ("OTHER", "Другое"),
)


def _sport_type_id(code: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"stoloto:sport-type:{code}")


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "sport_types",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_sport_types_code"),
    )
    op.create_index(
        "ix_sport_types_sort_order",
        "sport_types",
        ["sort_order", "id"],
        unique=False,
    )

    op.create_table(
        "events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("author_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("sport_type_id", sa.UUID(), nullable=False),
        sa.Column("access_type", sa.String(length=20), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("time_zone", sa.String(length=64), nullable=True),
        sa.Column("place_name", sa.String(length=200), nullable=True),
        sa.Column("address", sa.String(length=500), nullable=False),
        sa.Column("latitude", sa.Double(), nullable=False),
        sa.Column("longitude", sa.Double(), nullable=False),
        sa.Column("equipment", sa.Text(), nullable=True),
        sa.Column("restrictions", sa.Text(), nullable=True),
        sa.Column("max_participants", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("ends_at > starts_at", name="ck_events_time_range"),
        sa.CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_events_latitude_range"),
        sa.CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_events_longitude_range"),
        sa.CheckConstraint(
            "max_participants IS NULL OR max_participants > 0",
            name="ck_events_max_participants_positive",
        ),
        sa.CheckConstraint(
            "access_type IN ('OPEN', 'REGISTRATION', 'COMPETITION', 'PARTNER_SEARCH')",
            name="ck_events_access_type",
        ),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["sport_type_id"], ["sport_types.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_events_starts_at", "events", ["starts_at", "id"], unique=False)
    op.create_index("ix_events_ends_at", "events", ["ends_at"], unique=False)
    op.create_index("ix_events_sport_type_id", "events", ["sport_type_id"], unique=False)
    op.create_index("ix_events_access_type", "events", ["access_type"], unique=False)
    op.create_index("ix_events_author_id", "events", ["author_id"], unique=False)
    op.create_index(
        "ix_events_latitude_longitude",
        "events",
        ["latitude", "longitude"],
        unique=False,
    )

    op.create_table(
        "event_participants",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="GOING", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('GOING', 'CANCELLED')",
            name="ck_event_participants_status",
        ),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "event_id",
            "user_id",
            name="uq_event_participants_event_user",
        ),
    )
    op.create_index(
        "ix_event_participants_event_status",
        "event_participants",
        ["event_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_event_participants_user_id",
        "event_participants",
        ["user_id"],
        unique=False,
    )

    sport_types_table = sa.table(
        "sport_types",
        sa.column("id", sa.UUID()),
        sa.column("code", sa.String()),
        sa.column("name", sa.String()),
        sa.column("is_active", sa.Boolean()),
        sa.column("sort_order", sa.Integer()),
    )
    op.bulk_insert(
        sport_types_table,
        [
            {
                "id": _sport_type_id(code),
                "code": code,
                "name": name,
                "is_active": True,
                "sort_order": index,
            }
            for index, (code, name) in enumerate(SPORT_TYPES, start=1)
        ],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_event_participants_user_id", table_name="event_participants")
    op.drop_index("ix_event_participants_event_status", table_name="event_participants")
    op.drop_table("event_participants")

    op.drop_index("ix_events_latitude_longitude", table_name="events")
    op.drop_index("ix_events_author_id", table_name="events")
    op.drop_index("ix_events_access_type", table_name="events")
    op.drop_index("ix_events_sport_type_id", table_name="events")
    op.drop_index("ix_events_ends_at", table_name="events")
    op.drop_index("ix_events_starts_at", table_name="events")
    op.drop_table("events")

    op.drop_index("ix_sport_types_sort_order", table_name="sport_types")
    op.drop_table("sport_types")
