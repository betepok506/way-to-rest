"""add_product_mvp

Revision ID: f7a8b9c0d1e2
Revises: e6f7a8b9c0d1
Create Date: 2026-12-16 17:10:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "f7a8b9c0d1e2"
down_revision: str | Sequence[str] | None = "e6f7a8b9c0d1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_index("ix_events_created_at_id", "events", ["created_at", "id"], unique=False)
    op.execute(
        "CREATE INDEX ix_user_profiles_country_normalized ON user_profiles "
        "(lower(regexp_replace(btrim(country), '\\s+', ' ', 'g')))"
    )
    op.execute(
        "CREATE INDEX ix_user_profiles_region_normalized ON user_profiles "
        "(lower(regexp_replace(btrim(region), '\\s+', ' ', 'g')))"
    )
    op.execute(
        "CREATE INDEX ix_user_profiles_republic_normalized ON user_profiles "
        "(lower(regexp_replace(btrim(republic), '\\s+', ' ', 'g')))"
    )
    op.execute(
        "CREATE INDEX ix_user_profiles_city_normalized ON user_profiles "
        "(lower(regexp_replace(btrim(city), '\\s+', ' ', 'g')))"
    )

    op.create_table(
        "notifications",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=True),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("dedup_key", sa.String(length=255), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "dedup_key", name="uq_notifications_user_dedup"),
    )
    op.create_index(
        "ix_notifications_user_created",
        "notifications",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_notifications_user_read",
        "notifications",
        ["user_id", "read_at"],
        unique=False,
    )
    op.create_index(
        "ix_notifications_event_id",
        "notifications",
        ["event_id"],
        unique=False,
    )

    op.create_table(
        "communities",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("owner_id", sa.UUID(), nullable=False),
        sa.Column("country", sa.String(length=100), nullable=True),
        sa.Column("region", sa.String(length=100), nullable=True),
        sa.Column("republic", sa.String(length=100), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=True),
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
            "kind IN ('GROUP', 'COMMUNITY', 'FEDERATION')",
            name="ck_communities_kind",
        ),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_communities_name_id",
        "communities",
        ["name", "id"],
        unique=False,
    )
    op.create_index("ix_communities_city", "communities", ["city"], unique=False)

    op.create_table(
        "community_members",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("community_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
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
            "role IN ('OWNER', 'ADMIN', 'MEMBER')",
            name="ck_community_members_role",
        ),
        sa.ForeignKeyConstraint(["community_id"], ["communities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "community_id",
            "user_id",
            name="uq_community_members_community_user",
        ),
    )
    op.create_index(
        "uq_community_single_owner",
        "community_members",
        ["community_id"],
        unique=True,
        postgresql_where=sa.text("role = 'OWNER'"),
    )
    op.create_index(
        "ix_community_members_community_role",
        "community_members",
        ["community_id", "role"],
        unique=False,
    )
    op.create_index(
        "ix_community_members_user_id",
        "community_members",
        ["user_id"],
        unique=False,
    )

    op.add_column("events", sa.Column("community_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        "fk_events_community_id_communities",
        "events",
        "communities",
        ["community_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_events_community_id", "events", ["community_id"], unique=False)

    op.create_table(
        "workouts",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("calories", sa.Integer(), nullable=True),
        sa.Column("distance_km", sa.Double(), nullable=True),
        sa.Column("total_volume_kg", sa.Double(), nullable=True),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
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
        sa.CheckConstraint("kind IN ('RUNNING', 'GYM')", name="ck_workouts_kind"),
        sa.CheckConstraint("duration_minutes > 0", name="ck_workouts_duration_positive"),
        sa.CheckConstraint(
            "calories IS NULL OR calories >= 0",
            name="ck_workouts_calories_nonnegative",
        ),
        sa.CheckConstraint(
            "kind <> 'RUNNING' OR (distance_km IS NOT NULL AND distance_km > 0)",
            name="ck_workouts_running_distance",
        ),
        sa.CheckConstraint(
            "kind <> 'GYM' OR (total_volume_kg IS NOT NULL AND total_volume_kg >= 0)",
            name="ck_workouts_gym_volume",
        ),
        sa.CheckConstraint(
            "kind <> 'RUNNING' OR total_volume_kg IS NULL",
            name="ck_workouts_running_no_volume",
        ),
        sa.CheckConstraint(
            "kind <> 'GYM' OR distance_km IS NULL",
            name="ck_workouts_gym_no_distance",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_workouts_user_started_at",
        "workouts",
        ["user_id", "started_at"],
        unique=False,
    )
    op.create_index(
        "ix_workouts_user_kind",
        "workouts",
        ["user_id", "kind"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_workouts_user_kind", table_name="workouts")
    op.drop_index("ix_workouts_user_started_at", table_name="workouts")
    op.drop_table("workouts")

    op.drop_index("ix_events_community_id", table_name="events")
    op.drop_constraint("fk_events_community_id_communities", "events", type_="foreignkey")
    op.drop_column("events", "community_id")

    op.drop_index("ix_community_members_user_id", table_name="community_members")
    op.drop_index(
        "ix_community_members_community_role",
        table_name="community_members",
    )
    op.drop_index("uq_community_single_owner", table_name="community_members")
    op.drop_table("community_members")

    op.drop_index("ix_communities_city", table_name="communities")
    op.drop_index("ix_communities_name_id", table_name="communities")
    op.drop_table("communities")

    op.drop_index("ix_notifications_event_id", table_name="notifications")
    op.drop_index("ix_notifications_user_read", table_name="notifications")
    op.drop_index("ix_notifications_user_created", table_name="notifications")
    op.drop_table("notifications")

    op.execute("DROP INDEX ix_user_profiles_city_normalized")
    op.execute("DROP INDEX ix_user_profiles_republic_normalized")
    op.execute("DROP INDEX ix_user_profiles_region_normalized")
    op.execute("DROP INDEX ix_user_profiles_country_normalized")
    op.drop_index("ix_events_created_at_id", table_name="events")
