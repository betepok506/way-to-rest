# RFC-006/INV-G15/G17: ORM-модели; все datetime — timezone=True (UTC).

import uuid
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from geoalchemy2 import Geometry
from geoalchemy2.elements import WKBElement, WKTElement
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    column_property,
    mapped_column,
    relationship,
)

from app.domain.entities import ParticipantStatus


class Base(DeclarativeBase):
    pass


class UserORM(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(150), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class UserProfileORM(Base):
    __tablename__ = "user_profiles"

    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    country: Mapped[str | None] = mapped_column(String(100), nullable=True)
    region: Mapped[str | None] = mapped_column(String(100), nullable=True)
    republic: Mapped[str | None] = mapped_column(String(100), nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    time_zone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    middle_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    category_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("participant_categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


Index(
    "ix_user_profiles_country_normalized",
    func.lower(func.regexp_replace(func.btrim(UserProfileORM.country), r"\s+", " ", "g")),
)
Index(
    "ix_user_profiles_region_normalized",
    func.lower(func.regexp_replace(func.btrim(UserProfileORM.region), r"\s+", " ", "g")),
)
Index(
    "ix_user_profiles_republic_normalized",
    func.lower(func.regexp_replace(func.btrim(UserProfileORM.republic), r"\s+", " ", "g")),
)
Index(
    "ix_user_profiles_city_normalized",
    func.lower(func.regexp_replace(func.btrim(UserProfileORM.city), r"\s+", " ", "g")),
)
Index("ix_user_profiles_category_id", UserProfileORM.category_id)


class ParticipantCategoryORM(Base):
    """FEAT-015: категория участника и её коэффициент."""

    __tablename__ = "participant_categories"
    __table_args__ = (
        CheckConstraint(
            "code = upper(code) AND code ~ '^[A-Z][A-Z0-9_]{1,31}$'",
            name="ck_participant_categories_code",
        ),
        CheckConstraint(
            "length(btrim(name)) > 0",
            name="ck_participant_categories_name",
        ),
        CheckConstraint(
            "coefficient > 0 AND coefficient <= 1000000",
            name="ck_participant_categories_coefficient",
        ),
        UniqueConstraint("code", name="uq_participant_categories_code"),
        UniqueConstraint("name", name="uq_participant_categories_name"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    coefficient: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    sort_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class SportRatingFieldORM(Base):
    """FEAT-015: коэффициент параметра вида тренировки."""

    __tablename__ = "sport_rating_fields"
    __table_args__ = (
        CheckConstraint(
            "sport IN ('RUNNING', 'GYM', 'CYCLING', 'SWIMMING', 'WALKING', 'HIKING', 'OTHER')",
            name="ck_sport_rating_fields_sport",
        ),
        CheckConstraint(
            "metric IN ("
            "'duration_minutes', 'moving_time_seconds', 'distance_km', 'calories', "
            "'average_heart_rate', 'max_heart_rate', 'elevation_gain_m', "
            "'average_speed_kmh', 'max_speed_kmh', 'total_volume_kg')",
            name="ck_sport_rating_fields_metric",
        ),
        CheckConstraint(
            "coefficient >= 0 AND coefficient <= 1000000",
            name="ck_sport_rating_fields_coefficient",
        ),
        UniqueConstraint(
            "sport",
            "metric",
            name="uq_sport_rating_fields_sport_metric",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sport: Mapped[str] = mapped_column(String(16), nullable=False)
    metric: Mapped[str] = mapped_column(String(32), nullable=False)
    coefficient: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class RatingTitleORM(Base):
    """FEAT-015: титул рейтинга по виду или общий (ALL)."""

    __tablename__ = "rating_titles"
    __table_args__ = (
        CheckConstraint(
            "sport IN ("
            "'ALL', 'RUNNING', 'GYM', 'CYCLING', 'SWIMMING', 'WALKING', 'HIKING', 'OTHER')",
            name="ck_rating_titles_sport",
        ),
        CheckConstraint(
            "color ~ '^#[0-9A-Fa-f]{6}$'",
            name="ck_rating_titles_color",
        ),
        CheckConstraint("min_points >= 0", name="ck_rating_titles_min_points"),
        UniqueConstraint("sport", "min_points", name="uq_rating_titles_sport_min_points"),
        UniqueConstraint("sport", "title", name="uq_rating_titles_sport_title"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sport: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    color: Mapped[str] = mapped_column(String(7), nullable=False)
    min_points: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class AchievementORM(Base):
    """FEAT-015: определение достижения (прогресс вычисляется на чтении)."""

    __tablename__ = "achievements"
    __table_args__ = (
        CheckConstraint(
            "metric IN ('total_workouts', 'total_distance_km', "
            "'total_duration_minutes', 'total_calories')",
            name="ck_achievements_metric",
        ),
        CheckConstraint("threshold > 0", name="ck_achievements_threshold"),
        CheckConstraint("color ~ '^#[0-9A-Fa-f]{6}$'", name="ck_achievements_color"),
        UniqueConstraint("code", name="uq_achievements_code"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    color: Mapped[str] = mapped_column(String(7), nullable=False)
    metric: Mapped[str] = mapped_column(String(32), nullable=False)
    threshold: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    sort_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class ApiTokenORM(Base):
    """Длинные API-ключи (принцип wger `Token <key>`)."""

    __tablename__ = "api_tokens"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class OutstandingTokenORM(Base):
    """Учтённые refresh-токены (аналог SimpleJWT OutstandingToken)."""

    __tablename__ = "outstanding_tokens"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    jti: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class BlacklistedTokenORM(Base):
    """Отозванные refresh-токены (blacklist после ротации или logout)."""

    __tablename__ = "blacklisted_tokens"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    jti: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    blacklisted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class IdempotencyKeyORM(Base):
    """RFC-010: ключи идемпотентности и сохранённые ответы (TTL)."""

    __tablename__ = "idempotency_keys"
    __table_args__ = (UniqueConstraint("scope", "key", name="uq_idempotency_keys_scope_key"),)

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    scope: Mapped[str] = mapped_column(String(128), nullable=False)
    key: Mapped[str] = mapped_column(String(255), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    response_body: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    response_headers: Mapped[list[list[str]] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )


class SportTypeORM(Base):
    """FEAT-001: справочник видов спорта."""

    __tablename__ = "sport_types"
    __table_args__ = (
        UniqueConstraint("code", name="uq_sport_types_code"),
        Index("ix_sport_types_sort_order", "sort_order", "id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class EventParticipantORM(Base):
    """FEAT-001: отклик пользователя на событие."""

    __tablename__ = "event_participants"
    __table_args__ = (
        UniqueConstraint("event_id", "user_id", name="uq_event_participants_event_user"),
        CheckConstraint(
            "status IN ('GOING', 'CANCELLED')",
            name="ck_event_participants_status",
        ),
        Index("ix_event_participants_event_status", "event_id", "status"),
        Index("ix_event_participants_user_id", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("events.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="GOING")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    user: Mapped[UserORM] = relationship(UserORM, lazy="raise")


class CommunityMemberORM(Base):
    """Участник сообщества, группы или федерации."""

    __tablename__ = "community_members"
    __table_args__ = (
        UniqueConstraint("community_id", "user_id", name="uq_community_members_community_user"),
        CheckConstraint(
            "role IN ('OWNER', 'ADMIN', 'MEMBER')",
            name="ck_community_members_role",
        ),
        Index(
            "uq_community_single_owner",
            "community_id",
            unique=True,
            postgresql_where=text("role = 'OWNER'"),
        ),
        Index("ix_community_members_community_role", "community_id", "role"),
        Index("ix_community_members_user_id", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    community_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("communities.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    user: Mapped[UserORM] = relationship(UserORM, lazy="raise")


class CommunityORM(Base):
    """Группа, сообщество или федерация."""

    __tablename__ = "communities"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('GROUP', 'COMMUNITY', 'FEDERATION')",
            name="ck_communities_kind",
        ),
        Index("ix_communities_name_id", "name", "id"),
        Index("ix_communities_city", "city"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    owner_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    country: Mapped[str | None] = mapped_column(String(100), nullable=True)
    region: Mapped[str | None] = mapped_column(String(100), nullable=True)
    republic: Mapped[str | None] = mapped_column(String(100), nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    owner: Mapped[UserORM] = relationship(UserORM, lazy="raise")
    members_count: Mapped[int] = column_property(
        select(func.count(CommunityMemberORM.id))
        .where(CommunityMemberORM.community_id == id)  # noqa: A003
        .correlate_except(CommunityMemberORM)
        .scalar_subquery()
    )


class EventORM(Base):
    """FEAT-001: событие на карте."""

    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="ck_events_time_range"),
        CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_events_latitude_range"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_events_longitude_range"),
        CheckConstraint(
            "max_participants IS NULL OR max_participants > 0",
            name="ck_events_max_participants_positive",
        ),
        CheckConstraint(
            "access_type IN ('OPEN', 'REGISTRATION', 'COMPETITION', 'PARTNER_SEARCH')",
            name="ck_events_access_type",
        ),
        Index("ix_events_starts_at", "starts_at", "id"),
        Index("ix_events_ends_at", "ends_at"),
        Index("ix_events_created_at_id", "created_at", "id"),
        Index("ix_events_sport_type_id", "sport_type_id"),
        Index("ix_events_access_type", "access_type"),
        Index("ix_events_author_id", "author_id"),
        Index("ix_events_community_id", "community_id"),
        Index("ix_events_latitude_longitude", "latitude", "longitude"),
        Index("ix_events_location", "location", postgresql_using="gist"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    author_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    sport_type_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("sport_types.id", ondelete="RESTRICT"),
        nullable=False,
    )
    community_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("communities.id", ondelete="SET NULL"),
        nullable=True,
    )
    access_type: Mapped[str] = mapped_column(String(20), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    time_zone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    place_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    address: Mapped[str] = mapped_column(String(500), nullable=False)
    latitude: Mapped[float] = mapped_column(Double, nullable=False)
    longitude: Mapped[float] = mapped_column(Double, nullable=False)
    location: Mapped[WKBElement | WKTElement] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=False),
        nullable=False,
    )
    equipment: Mapped[str | None] = mapped_column(Text, nullable=True)
    restrictions: Mapped[str | None] = mapped_column(Text, nullable=True)
    max_participants: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    author: Mapped[UserORM] = relationship(UserORM, lazy="raise")
    sport_type: Mapped[SportTypeORM] = relationship(SportTypeORM, lazy="raise")
    community: Mapped[CommunityORM | None] = relationship(CommunityORM, lazy="raise")
    participants_count: Mapped[int] = column_property(
        select(func.count(EventParticipantORM.id))
        .where(
            EventParticipantORM.event_id == id,  # noqa: A003
            EventParticipantORM.status == ParticipantStatus.GOING.value,
        )
        .correlate_except(EventParticipantORM)
        .scalar_subquery()
    )


class NotificationORM(Base):
    """In-app уведомления пользователей."""

    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "dedup_key", name="uq_notifications_user_dedup"),
        Index("ix_notifications_user_created", "user_id", text("created_at DESC")),
        Index("ix_notifications_user_read", "user_id", "read_at"),
        Index("ix_notifications_event_id", "event_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    event_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("events.id", ondelete="SET NULL"),
        nullable=True,
    )
    payload: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    dedup_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )


class WorkoutORM(Base):
    """Тренировка пользователя."""

    __tablename__ = "workouts"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('RUNNING', 'GYM', 'CYCLING', 'SWIMMING', 'WALKING', 'HIKING', 'OTHER')",
            name="ck_workouts_kind",
        ),
        CheckConstraint(
            "source IN ('MANUAL', 'GPX', 'TCX', 'FIT')",
            name="ck_workouts_source",
        ),
        CheckConstraint("duration_minutes > 0", name="ck_workouts_duration_positive"),
        CheckConstraint(
            "calories IS NULL OR calories >= 0",
            name="ck_workouts_calories_nonnegative",
        ),
        CheckConstraint(
            "kind <> 'GYM' OR ("
            "total_volume_kg IS NOT NULL AND total_volume_kg >= 0 AND distance_km IS NULL)",
            name="ck_workouts_gym_fields",
        ),
        CheckConstraint(
            "kind = 'GYM' OR ("
            "distance_km IS NOT NULL AND distance_km > 0 AND total_volume_kg IS NULL)",
            name="ck_workouts_cardio_fields",
        ),
        CheckConstraint(
            "source <> 'MANUAL' OR external_id IS NULL",
            name="ck_workouts_manual_external_id",
        ),
        CheckConstraint(
            "source = 'MANUAL' OR external_id IS NOT NULL",
            name="ck_workouts_import_external_id",
        ),
        CheckConstraint(
            "source = 'MANUAL' OR imported_at IS NOT NULL",
            name="ck_workouts_imported_at",
        ),
        CheckConstraint(
            "title IS NULL OR length(btrim(title)) > 0",
            name="ck_workouts_title",
        ),
        CheckConstraint(
            "(average_heart_rate IS NULL OR average_heart_rate BETWEEN 30 AND 250) AND "
            "(max_heart_rate IS NULL OR max_heart_rate BETWEEN 30 AND 250)",
            name="ck_workouts_heart_rate",
        ),
        CheckConstraint(
            "(moving_time_seconds IS NULL OR moving_time_seconds >= 0) AND "
            "(elevation_gain_m IS NULL OR elevation_gain_m >= 0) AND "
            "(average_speed_kmh IS NULL OR average_speed_kmh >= 0) AND "
            "(max_speed_kmh IS NULL OR max_speed_kmh >= 0)",
            name="ck_workouts_metrics_nonnegative",
        ),
        Index("ix_workouts_user_started_at", "user_id", "started_at"),
        Index("ix_workouts_user_kind", "user_id", "kind"),
        Index("ix_workouts_started_at_kind", "started_at", "kind"),
        Index(
            "uq_workouts_user_source_external",
            "user_id",
            "source",
            "external_id",
            unique=True,
            postgresql_where=text("external_id IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    calories: Mapped[int | None] = mapped_column(Integer, nullable=True)
    distance_km: Mapped[float | None] = mapped_column(Double, nullable=True)
    total_volume_kg: Mapped[float | None] = mapped_column(Double, nullable=True)
    details: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    title: Mapped[str | None] = mapped_column(String(150), nullable=True)
    source: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="MANUAL",
        server_default="MANUAL",
    )
    external_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    imported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    moving_time_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    average_heart_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_heart_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    elevation_gain_m: Mapped[float | None] = mapped_column(Double, nullable=True)
    average_speed_kmh: Mapped[float | None] = mapped_column(Double, nullable=True)
    max_speed_kmh: Mapped[float | None] = mapped_column(Double, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class WorkoutTrackORM(Base):
    """Трек тренировки: маршрут, сэмплы и сплиты."""

    __tablename__ = "workout_tracks"
    __table_args__ = (
        CheckConstraint("point_count > 0", name="ck_workout_tracks_point_count"),
        CheckConstraint("jsonb_typeof(route) = 'array'", name="ck_workout_tracks_route"),
        CheckConstraint("jsonb_typeof(samples) = 'object'", name="ck_workout_tracks_samples"),
        CheckConstraint("jsonb_typeof(splits) = 'array'", name="ck_workout_tracks_splits"),
    )

    workout_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("workouts.id", ondelete="CASCADE"),
        primary_key=True,
    )
    route: Mapped[list[list[float]]] = mapped_column(JSONB, nullable=False)
    samples: Mapped[dict[str, list[float | int | None]]] = mapped_column(JSONB, nullable=False)
    splits: Mapped[list[dict[str, object]]] = mapped_column(JSONB, nullable=False)
    has_gps: Mapped[bool] = mapped_column(Boolean, nullable=False)
    point_count: Mapped[int] = mapped_column(Integer, nullable=False)
    file_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
