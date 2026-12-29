"""workouts import metadata and tracks

Revision ID: b1c2d3e4f5a6
Revises: a8b9c0d1e2f3
Create Date: 2026-12-28 18:20:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "b1c2d3e4f5a6"
down_revision: str | Sequence[str] | None = "a8b9c0d1e2f3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Расширяет тренировки импортом и добавляет таблицу треков."""
    op.add_column("workouts", sa.Column("title", sa.String(length=150), nullable=True))
    op.add_column(
        "workouts",
        sa.Column(
            "source",
            sa.String(length=16),
            nullable=False,
            server_default="MANUAL",
        ),
    )
    op.add_column("workouts", sa.Column("external_id", sa.String(length=64), nullable=True))
    op.add_column(
        "workouts",
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "workouts",
        sa.Column("moving_time_seconds", sa.Integer(), nullable=True),
    )
    op.add_column(
        "workouts",
        sa.Column("average_heart_rate", sa.Integer(), nullable=True),
    )
    op.add_column(
        "workouts",
        sa.Column("max_heart_rate", sa.Integer(), nullable=True),
    )
    op.add_column(
        "workouts",
        sa.Column("elevation_gain_m", sa.Double(), nullable=True),
    )
    op.add_column(
        "workouts",
        sa.Column("average_speed_kmh", sa.Double(), nullable=True),
    )
    op.add_column(
        "workouts",
        sa.Column("max_speed_kmh", sa.Double(), nullable=True),
    )

    for constraint in (
        "ck_workouts_kind",
        "ck_workouts_running_distance",
        "ck_workouts_gym_volume",
        "ck_workouts_running_no_volume",
        "ck_workouts_gym_no_distance",
    ):
        op.drop_constraint(constraint, "workouts", type_="check")

    op.create_check_constraint(
        "ck_workouts_kind",
        "workouts",
        "kind IN ('RUNNING', 'GYM', 'CYCLING', 'SWIMMING', 'WALKING', 'HIKING', 'OTHER')",
    )
    op.create_check_constraint(
        "ck_workouts_source",
        "workouts",
        "source IN ('MANUAL', 'GPX', 'TCX', 'FIT')",
    )
    op.create_check_constraint(
        "ck_workouts_gym_fields",
        "workouts",
        "kind <> 'GYM' OR ("
        "total_volume_kg IS NOT NULL AND total_volume_kg >= 0 AND distance_km IS NULL)",
    )
    op.create_check_constraint(
        "ck_workouts_cardio_fields",
        "workouts",
        "kind = 'GYM' OR ("
        "distance_km IS NOT NULL AND distance_km > 0 AND total_volume_kg IS NULL)",
    )
    op.create_check_constraint(
        "ck_workouts_manual_external_id",
        "workouts",
        "source <> 'MANUAL' OR external_id IS NULL",
    )
    op.create_check_constraint(
        "ck_workouts_import_external_id",
        "workouts",
        "source = 'MANUAL' OR external_id IS NOT NULL",
    )
    op.create_check_constraint(
        "ck_workouts_imported_at",
        "workouts",
        "source = 'MANUAL' OR imported_at IS NOT NULL",
    )
    op.create_check_constraint(
        "ck_workouts_title",
        "workouts",
        "title IS NULL OR length(btrim(title)) > 0",
    )
    op.create_check_constraint(
        "ck_workouts_heart_rate",
        "workouts",
        "(average_heart_rate IS NULL OR average_heart_rate BETWEEN 30 AND 250) AND "
        "(max_heart_rate IS NULL OR max_heart_rate BETWEEN 30 AND 250)",
    )
    op.create_check_constraint(
        "ck_workouts_metrics_nonnegative",
        "workouts",
        "(moving_time_seconds IS NULL OR moving_time_seconds >= 0) AND "
        "(elevation_gain_m IS NULL OR elevation_gain_m >= 0) AND "
        "(average_speed_kmh IS NULL OR average_speed_kmh >= 0) AND "
        "(max_speed_kmh IS NULL OR max_speed_kmh >= 0)",
    )
    op.create_index(
        "uq_workouts_user_source_external",
        "workouts",
        ["user_id", "source", "external_id"],
        unique=True,
        postgresql_where=sa.text("external_id IS NOT NULL"),
    )

    op.create_table(
        "workout_tracks",
        sa.Column("workout_id", sa.UUID(), nullable=False),
        sa.Column(
            "route",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "samples",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "splits",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("has_gps", sa.Boolean(), nullable=False),
        sa.Column("point_count", sa.Integer(), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("point_count > 0", name="ck_workout_tracks_point_count"),
        sa.CheckConstraint("jsonb_typeof(route) = 'array'", name="ck_workout_tracks_route"),
        sa.CheckConstraint("jsonb_typeof(samples) = 'object'", name="ck_workout_tracks_samples"),
        sa.CheckConstraint("jsonb_typeof(splits) = 'array'", name="ck_workout_tracks_splits"),
        sa.ForeignKeyConstraint(["workout_id"], ["workouts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("workout_id"),
    )


def downgrade() -> None:
    """Откатывает импорт и треки."""
    op.drop_table("workout_tracks")
    op.drop_index("uq_workouts_user_source_external", table_name="workouts")
    for constraint in (
        "ck_workouts_metrics_nonnegative",
        "ck_workouts_heart_rate",
        "ck_workouts_title",
        "ck_workouts_imported_at",
        "ck_workouts_import_external_id",
        "ck_workouts_manual_external_id",
        "ck_workouts_cardio_fields",
        "ck_workouts_gym_fields",
        "ck_workouts_source",
        "ck_workouts_kind",
    ):
        op.drop_constraint(constraint, "workouts", type_="check")

    op.create_check_constraint(
        "ck_workouts_kind",
        "workouts",
        "kind IN ('RUNNING', 'GYM')",
    )
    op.create_check_constraint(
        "ck_workouts_running_distance",
        "workouts",
        "kind <> 'RUNNING' OR (distance_km IS NOT NULL AND distance_km > 0)",
    )
    op.create_check_constraint(
        "ck_workouts_gym_volume",
        "workouts",
        "kind <> 'GYM' OR (total_volume_kg IS NOT NULL AND total_volume_kg >= 0)",
    )
    op.create_check_constraint(
        "ck_workouts_running_no_volume",
        "workouts",
        "kind <> 'RUNNING' OR total_volume_kg IS NULL",
    )
    op.create_check_constraint(
        "ck_workouts_gym_no_distance",
        "workouts",
        "kind <> 'GYM' OR distance_km IS NULL",
    )

    for column in (
        "max_speed_kmh",
        "average_speed_kmh",
        "elevation_gain_m",
        "max_heart_rate",
        "average_heart_rate",
        "moving_time_seconds",
        "imported_at",
        "external_id",
        "source",
        "title",
    ):
        op.drop_column("workouts", column)
