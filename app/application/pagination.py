# FEAT-001: непрозрачные курсоры keyset-пагинации.

import base64
import binascii
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from app.core.exceptions import DomainError
from app.domain.entities import EventSortField, RatingScope, SortOrder


@dataclass(frozen=True, slots=True)
class EventCursor:
    sort: EventSortField
    order: SortOrder
    key: datetime
    id: UUID
    filters_hash: str


@dataclass(frozen=True, slots=True)
class SportTypeCursor:
    sort_order: int
    id: UUID


@dataclass(frozen=True, slots=True)
class ParticipantCursor:
    created_at: datetime
    id: UUID


@dataclass(frozen=True, slots=True)
class NotificationCursor:
    unread_only: bool
    created_at: datetime
    id: UUID


@dataclass(frozen=True, slots=True)
class CommunityCursor:
    name: str
    id: UUID
    filters_hash: str


@dataclass(frozen=True, slots=True)
class CommunityMemberCursor:
    created_at: datetime
    id: UUID


@dataclass(frozen=True, slots=True)
class WorkoutCursor:
    started_at: datetime
    id: UUID
    filters_hash: str


@dataclass(frozen=True, slots=True)
class RatingCursor:
    scope: RatingScope
    country: str | None
    region: str | None
    republic: str | None
    city: str | None
    community_id: UUID | None
    score: int
    user_id: UUID


@dataclass(frozen=True, slots=True)
class RankingCursor:
    rating: int
    user_id: UUID
    filters_hash: str


def _invalid_cursor() -> DomainError:
    return DomainError("INVALID_CURSOR", "Неверный курсор", 400)


def _encode(payload: dict[str, object]) -> str:
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode(cursor: str) -> dict[str, object]:
    padding = "=" * (-len(cursor) % 4)
    try:
        raw = base64.urlsafe_b64decode(cursor + padding)
        payload_obj: object = json.loads(raw)
    except (ValueError, binascii.Error, UnicodeDecodeError) as exc:
        raise _invalid_cursor() from exc
    if not isinstance(payload_obj, dict):
        raise _invalid_cursor()
    payload: dict[str, object] = {}
    for key, value in payload_obj.items():
        if not isinstance(key, str):
            raise _invalid_cursor()
        payload[key] = value
    return payload


def _get_str(payload: dict[str, object], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str):
        raise _invalid_cursor()
    return value


def _get_int(payload: dict[str, object], key: str) -> int:
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise _invalid_cursor()
    return value


def _get_uuid(payload: dict[str, object], key: str) -> UUID:
    try:
        return UUID(_get_str(payload, key))
    except ValueError as exc:
        raise _invalid_cursor() from exc


def _get_optional_str(payload: dict[str, object], key: str) -> str | None:
    value = payload.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise _invalid_cursor()
    return value


def _get_optional_uuid(payload: dict[str, object], key: str) -> UUID | None:
    value = payload.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise _invalid_cursor()
    try:
        return UUID(value)
    except ValueError as exc:
        raise _invalid_cursor() from exc


def _get_datetime(payload: dict[str, object], key: str) -> datetime:
    try:
        value = datetime.fromisoformat(_get_str(payload, key))
    except ValueError as exc:
        raise _invalid_cursor() from exc
    if value.tzinfo is None:
        raise _invalid_cursor()
    return value.astimezone(UTC)


def encode_event_cursor(
    sort: EventSortField,
    order: SortOrder,
    key: datetime,
    event_id: UUID,
    filters_hash: str,
) -> str:
    return _encode(
        {
            "sort": sort.value,
            "order": order.value,
            "key": key.isoformat(),
            "id": str(event_id),
            "filters_hash": filters_hash,
        }
    )


def decode_event_cursor(cursor: str) -> EventCursor:
    payload = _decode(cursor)
    try:
        sort = EventSortField(_get_str(payload, "sort"))
        order = SortOrder(_get_str(payload, "order"))
    except ValueError as exc:
        raise _invalid_cursor() from exc
    return EventCursor(
        sort=sort,
        order=order,
        key=_get_datetime(payload, "key"),
        id=_get_uuid(payload, "id"),
        filters_hash=_get_str(payload, "filters_hash"),
    )


def encode_sport_type_cursor(sort_order: int, sport_type_id: UUID) -> str:
    return _encode({"sort_order": sort_order, "id": str(sport_type_id)})


def decode_sport_type_cursor(cursor: str) -> SportTypeCursor:
    payload = _decode(cursor)
    return SportTypeCursor(
        sort_order=_get_int(payload, "sort_order"),
        id=_get_uuid(payload, "id"),
    )


def encode_participant_cursor(created_at: datetime, participant_id: UUID) -> str:
    return _encode({"created_at": created_at.isoformat(), "id": str(participant_id)})


def decode_participant_cursor(cursor: str) -> ParticipantCursor:
    payload = _decode(cursor)
    return ParticipantCursor(
        created_at=_get_datetime(payload, "created_at"),
        id=_get_uuid(payload, "id"),
    )


def encode_notification_cursor(
    unread_only: bool,
    created_at: datetime,
    notification_id: UUID,
) -> str:
    return _encode(
        {
            "unread_only": unread_only,
            "created_at": created_at.isoformat(),
            "id": str(notification_id),
        }
    )


def decode_notification_cursor(cursor: str) -> NotificationCursor:
    payload = _decode(cursor)
    value = payload.get("unread_only")
    if not isinstance(value, bool):
        raise _invalid_cursor()
    return NotificationCursor(
        unread_only=value,
        created_at=_get_datetime(payload, "created_at"),
        id=_get_uuid(payload, "id"),
    )


def encode_community_cursor(name: str, community_id: UUID, filters_hash: str) -> str:
    return _encode({"name": name, "id": str(community_id), "filters_hash": filters_hash})


def decode_community_cursor(cursor: str) -> CommunityCursor:
    payload = _decode(cursor)
    return CommunityCursor(
        name=_get_str(payload, "name"),
        id=_get_uuid(payload, "id"),
        filters_hash=_get_str(payload, "filters_hash"),
    )


def encode_community_member_cursor(created_at: datetime, member_id: UUID) -> str:
    return _encode({"created_at": created_at.isoformat(), "id": str(member_id)})


def decode_community_member_cursor(cursor: str) -> CommunityMemberCursor:
    payload = _decode(cursor)
    return CommunityMemberCursor(
        created_at=_get_datetime(payload, "created_at"),
        id=_get_uuid(payload, "id"),
    )


def encode_workout_cursor(
    started_at: datetime,
    workout_id: UUID,
    filters_hash: str,
) -> str:
    return _encode(
        {
            "started_at": started_at.isoformat(),
            "id": str(workout_id),
            "filters_hash": filters_hash,
        }
    )


def decode_workout_cursor(cursor: str) -> WorkoutCursor:
    payload = _decode(cursor)
    return WorkoutCursor(
        started_at=_get_datetime(payload, "started_at"),
        id=_get_uuid(payload, "id"),
        filters_hash=_get_str(payload, "filters_hash"),
    )


def encode_rating_cursor(
    *,
    scope: RatingScope,
    country: str | None,
    region: str | None,
    republic: str | None,
    city: str | None,
    community_id: UUID | None,
    score: int,
    user_id: UUID,
) -> str:
    return _encode(
        {
            "scope": scope.value,
            "country": country,
            "region": region,
            "republic": republic,
            "city": city,
            "community_id": str(community_id) if community_id is not None else None,
            "score": score,
            "user_id": str(user_id),
        }
    )


def decode_rating_cursor(cursor: str) -> RatingCursor:
    payload = _decode(cursor)
    try:
        scope = RatingScope(_get_str(payload, "scope"))
    except ValueError as exc:
        raise _invalid_cursor() from exc
    return RatingCursor(
        scope=scope,
        country=_get_optional_str(payload, "country"),
        region=_get_optional_str(payload, "region"),
        republic=_get_optional_str(payload, "republic"),
        city=_get_optional_str(payload, "city"),
        community_id=_get_optional_uuid(payload, "community_id"),
        score=_get_int(payload, "score"),
        user_id=_get_uuid(payload, "user_id"),
    )


def encode_ranking_cursor(
    rating: int,
    user_id: UUID,
    filters_hash: str,
) -> str:
    return _encode(
        {
            "rating": rating,
            "user_id": str(user_id),
            "filters_hash": filters_hash,
        }
    )


def decode_ranking_cursor(cursor: str) -> RankingCursor:
    payload = _decode(cursor)
    return RankingCursor(
        rating=_get_int(payload, "rating"),
        user_id=_get_uuid(payload, "user_id"),
        filters_hash=_get_str(payload, "filters_hash"),
    )
