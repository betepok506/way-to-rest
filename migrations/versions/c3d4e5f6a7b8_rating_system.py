"""rating_system

Revision ID: c3d4e5f6a7b8
Revises: b1c2d3e4f5a6
Create Date: 2026-12-29 16:30:00.000000

"""

import uuid
from collections.abc import Sequence
from decimal import Decimal

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c3d4e5f6a7b8"
down_revision: str | Sequence[str] | None = "b1c2d3e4f5a6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SPORT_FIELDS: dict[str, tuple[tuple[str, str], ...]] = {
    "RUNNING": (
        ("distance_km", "10.0000"),
        ("duration_minutes", "0.5000"),
        ("calories", "0.0200"),
        ("elevation_gain_m", "0.1000"),
    ),
    "CYCLING": (
        ("distance_km", "3.0000"),
        ("duration_minutes", "0.4000"),
        ("calories", "0.0100"),
    ),
    "SWIMMING": (
        ("distance_km", "30.0000"),
        ("duration_minutes", "0.5000"),
    ),
    "WALKING": (
        ("distance_km", "4.0000"),
        ("duration_minutes", "0.3000"),
    ),
    "HIKING": (
        ("distance_km", "5.0000"),
        ("duration_minutes", "0.3000"),
        ("elevation_gain_m", "0.2000"),
    ),
    "GYM": (
        ("duration_minutes", "0.5000"),
        ("total_volume_kg", "0.0100"),
        ("calories", "0.0200"),
    ),
    "OTHER": (
        ("duration_minutes", "0.5000"),
        ("calories", "0.0100"),
    ),
}

CATEGORIES: tuple[tuple[str, str, str, int], ...] = (
    ("AMATEUR", "Любитель", "1.0000", 1),
    ("PROFESSIONAL", "Профессионал", "1.1000", 2),
    ("KMS", "КМС", "1.2000", 3),
    ("MS", "Мастер спорта", "1.3500", 4),
    ("MSMK", "Мастер спорта международного класса", "1.5000", 5),
)

TITLE_TIERS: tuple[tuple[str, str, int], ...] = (
    ("Новичок", "#6B7280", 0),
    ("Любитель", "#16A34A", 100),
    ("Продвинутый", "#2563EB", 300),
    ("Эксперт", "#7C3AED", 600),
    ("Мастер", "#D97706", 1000),
    ("Легенда", "#DC2626", 1500),
)

TITLE_SPORTS: tuple[str, ...] = (
    "ALL",
    "RUNNING",
    "GYM",
    "CYCLING",
    "SWIMMING",
    "WALKING",
    "HIKING",
    "OTHER",
)

ACHIEVEMENTS: tuple[tuple[str, str, str, str, str, str, int], ...] = (
    (
        "FIRST_WORKOUT",
        "Первая тренировка",
        "Завершите первую тренировку",
        "#16A34A",
        "total_workouts",
        "1",
        1,
    ),
    (
        "WORKOUTS_10",
        "10 тренировок",
        "Завершите 10 тренировок",
        "#2563EB",
        "total_workouts",
        "10",
        2,
    ),
    (
        "WORKOUTS_50",
        "50 тренировок",
        "Завершите 50 тренировок",
        "#7C3AED",
        "total_workouts",
        "50",
        3,
    ),
    (
        "DISTANCE_100",
        "100 километров",
        "Суммарная дистанция 100 км",
        "#0891B2",
        "total_distance_km",
        "100",
        4,
    ),
    (
        "DISTANCE_500",
        "500 километров",
        "Суммарная дистанция 500 км",
        "#DB2777",
        "total_distance_km",
        "500",
        5,
    ),
    (
        "HOURS_10",
        "10 часов",
        "Суммарная длительность 10 часов",
        "#D97706",
        "total_duration_minutes",
        "600",
        6,
    ),
    (
        "CALORIES_10000",
        "10 000 калорий",
        "Сожгите 10 000 калорий",
        "#DC2626",
        "total_calories",
        "10000",
        7,
    ),
)


def _seed_id(entity: str, key: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"waytorest:rating:{entity}:{key}")


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "participant_categories",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("coefficient", sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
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
            "code = upper(code) AND code ~ '^[A-Z][A-Z0-9_]{1,31}$'",
            name="ck_participant_categories_code",
        ),
        sa.CheckConstraint(
            "length(btrim(name)) > 0",
            name="ck_participant_categories_name",
        ),
        sa.CheckConstraint(
            "coefficient > 0 AND coefficient <= 1000000",
            name="ck_participant_categories_coefficient",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_participant_categories_code"),
        sa.UniqueConstraint("name", name="uq_participant_categories_name"),
    )

    op.create_table(
        "sport_rating_fields",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("sport", sa.String(length=16), nullable=False),
        sa.Column("metric", sa.String(length=32), nullable=False),
        sa.Column("coefficient", sa.Numeric(precision=12, scale=4), nullable=False),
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
            "sport IN ('RUNNING', 'GYM', 'CYCLING', 'SWIMMING', 'WALKING', 'HIKING', 'OTHER')",
            name="ck_sport_rating_fields_sport",
        ),
        sa.CheckConstraint(
            "metric IN ("
            "'duration_minutes', 'moving_time_seconds', 'distance_km', 'calories', "
            "'average_heart_rate', 'max_heart_rate', 'elevation_gain_m', "
            "'average_speed_kmh', 'max_speed_kmh', 'total_volume_kg')",
            name="ck_sport_rating_fields_metric",
        ),
        sa.CheckConstraint(
            "coefficient >= 0 AND coefficient <= 1000000",
            name="ck_sport_rating_fields_coefficient",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "sport",
            "metric",
            name="uq_sport_rating_fields_sport_metric",
        ),
    )

    op.create_table(
        "rating_titles",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("sport", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=100), nullable=False),
        sa.Column("color", sa.String(length=7), nullable=False),
        sa.Column("min_points", sa.Integer(), nullable=False),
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
            "sport IN ("
            "'ALL', 'RUNNING', 'GYM', 'CYCLING', 'SWIMMING', 'WALKING', 'HIKING', 'OTHER')",
            name="ck_rating_titles_sport",
        ),
        sa.CheckConstraint(
            "color ~ '^#[0-9A-Fa-f]{6}$'",
            name="ck_rating_titles_color",
        ),
        sa.CheckConstraint("min_points >= 0", name="ck_rating_titles_min_points"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "sport",
            "min_points",
            name="uq_rating_titles_sport_min_points",
        ),
        sa.UniqueConstraint("sport", "title", name="uq_rating_titles_sport_title"),
    )

    op.create_table(
        "achievements",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=100), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False),
        sa.Column("color", sa.String(length=7), nullable=False),
        sa.Column("metric", sa.String(length=32), nullable=False),
        sa.Column("threshold", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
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
            "metric IN ('total_workouts', 'total_distance_km', "
            "'total_duration_minutes', 'total_calories')",
            name="ck_achievements_metric",
        ),
        sa.CheckConstraint("threshold > 0", name="ck_achievements_threshold"),
        sa.CheckConstraint("color ~ '^#[0-9A-Fa-f]{6}$'", name="ck_achievements_color"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_achievements_code"),
    )

    op.add_column("user_profiles", sa.Column("first_name", sa.String(length=100), nullable=True))
    op.add_column("user_profiles", sa.Column("last_name", sa.String(length=100), nullable=True))
    op.add_column("user_profiles", sa.Column("middle_name", sa.String(length=100), nullable=True))
    op.add_column("user_profiles", sa.Column("category_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        "fk_user_profiles_category_id_participant_categories",
        "user_profiles",
        "participant_categories",
        ["category_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_user_profiles_category_id",
        "user_profiles",
        ["category_id"],
        unique=False,
    )
    op.create_index(
        "ix_workouts_started_at_kind",
        "workouts",
        ["started_at", "kind"],
        unique=False,
    )

    categories_table = sa.table(
        "participant_categories",
        sa.column("id", sa.UUID()),
        sa.column("code", sa.String()),
        sa.column("name", sa.String()),
        sa.column("coefficient", sa.Numeric(12, 4)),
        sa.column("sort_order", sa.Integer()),
    )
    op.bulk_insert(
        categories_table,
        [
            {
                "id": _seed_id("category", code),
                "code": code,
                "name": name,
                "coefficient": Decimal(coefficient),
                "sort_order": sort_order,
            }
            for code, name, coefficient, sort_order in CATEGORIES
        ],
    )
    op.execute(
        "UPDATE user_profiles SET category_id = "
        "(SELECT id FROM participant_categories WHERE code = 'AMATEUR') "
        "WHERE category_id IS NULL"
    )

    fields_table = sa.table(
        "sport_rating_fields",
        sa.column("id", sa.UUID()),
        sa.column("sport", sa.String()),
        sa.column("metric", sa.String()),
        sa.column("coefficient", sa.Numeric(12, 4)),
    )
    op.bulk_insert(
        fields_table,
        [
            {
                "id": _seed_id("field", f"{sport}:{metric}"),
                "sport": sport,
                "metric": metric,
                "coefficient": Decimal(coefficient),
            }
            for sport, fields in SPORT_FIELDS.items()
            for metric, coefficient in fields
        ],
    )

    titles_table = sa.table(
        "rating_titles",
        sa.column("id", sa.UUID()),
        sa.column("sport", sa.String()),
        sa.column("title", sa.String()),
        sa.column("color", sa.String()),
        sa.column("min_points", sa.Integer()),
    )
    op.bulk_insert(
        titles_table,
        [
            {
                "id": _seed_id("title", f"{sport}:{min_points}"),
                "sport": sport,
                "title": title,
                "color": color,
                "min_points": min_points,
            }
            for sport in TITLE_SPORTS
            for title, color, min_points in TITLE_TIERS
        ],
    )

    achievements_table = sa.table(
        "achievements",
        sa.column("id", sa.UUID()),
        sa.column("code", sa.String()),
        sa.column("title", sa.String()),
        sa.column("description", sa.String()),
        sa.column("color", sa.String()),
        sa.column("metric", sa.String()),
        sa.column("threshold", sa.Numeric(12, 2)),
        sa.column("sort_order", sa.Integer()),
    )
    op.bulk_insert(
        achievements_table,
        [
            {
                "id": _seed_id("achievement", code),
                "code": code,
                "title": title,
                "description": description,
                "color": color,
                "metric": metric,
                "threshold": Decimal(threshold),
                "sort_order": sort_order,
            }
            for code, title, description, color, metric, threshold, sort_order in ACHIEVEMENTS
        ],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_workouts_started_at_kind", table_name="workouts")
    op.drop_index("ix_user_profiles_category_id", table_name="user_profiles")
    op.drop_constraint(
        "fk_user_profiles_category_id_participant_categories",
        "user_profiles",
        type_="foreignkey",
    )
    op.drop_column("user_profiles", "category_id")
    op.drop_column("user_profiles", "middle_name")
    op.drop_column("user_profiles", "last_name")
    op.drop_column("user_profiles", "first_name")
    op.drop_table("achievements")
    op.drop_table("rating_titles")
    op.drop_table("sport_rating_fields")
    op.drop_table("participant_categories")
