# FEAT-001: интеграционные тесты событий, поиска, геофильтра и откликов.

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from geoalchemy2.elements import WKTElement
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import app.infrastructure.persistence.repositories.event_repository as event_repository_module
import app.presentation.api.dependencies as dependencies_module
from app.core.time import now_utc
from app.infrastructure.persistence.models import (
    EventORM,
    EventParticipantORM,
    SportTypeORM,
)
from tests.conftest import TEST_PASSWORD
from tests.factories import EventPayloadFactory, RegisterPayloadFactory


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _event_payload(default_sport_type_id: str, **overrides: object) -> dict[str, object]:
    overrides.setdefault("sport_type_id", default_sport_type_id)
    return EventPayloadFactory.build(**overrides)


async def _register_user(
    client: AsyncClient,
) -> tuple[dict[str, object], dict[str, str]]:
    payload = RegisterPayloadFactory.build()
    created = await client.post("/api/v2/auth/register", json=payload)
    assert created.status_code == 201, created.text
    login = await client.post(
        "/api/v2/auth/login",
        json={"login": payload["username"], "password": TEST_PASSWORD},
    )
    assert login.status_code == 200, login.text
    tokens = login.json()
    return created.json(), {"Authorization": f"Bearer {tokens['access_token']}"}


@pytest_asyncio.fixture
async def sport_type_ids(db_session: AsyncSession) -> dict[str, str]:
    result = await db_session.execute(select(SportTypeORM))
    return {orm.code: str(orm.id) for orm in result.scalars().all()}


@pytest_asyncio.fixture
async def create_event(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sport_type_ids: dict[str, str],
):
    async def _create(**overrides: object) -> dict[str, object]:
        payload = _event_payload(sport_type_ids["ATHLETICS"], **overrides)
        response = await client.post(
            "/api/v2/events",
            headers=auth_headers,
            json=payload,
        )
        assert response.status_code == 201, response.text
        return response.json()

    return _create


@pytest_asyncio.fixture
async def second_user(client: AsyncClient) -> tuple[dict[str, object], dict[str, str]]:
    return await _register_user(client)


@pytest_asyncio.fixture
async def third_user(client: AsyncClient) -> tuple[dict[str, object], dict[str, str]]:
    return await _register_user(client)


async def test_sport_types_are_seeded_and_sorted(client: AsyncClient) -> None:
    first = await client.get("/api/v2/sport-types", params={"limit": 2})
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["has_more"] is True
    assert body["next_cursor"]

    second = await client.get(
        "/api/v2/sport-types",
        params={"limit": 2, "cursor": body["next_cursor"]},
    )
    assert second.status_code == 200, second.text
    assert second.json()["items"]

    all_types = await client.get("/api/v2/sport-types", params={"limit": 100})
    assert all_types.status_code == 200, all_types.text
    items = all_types.json()["items"]
    assert len(items) >= 22
    assert "ATHLETICS" in {item["code"] for item in items}
    assert [item["sort_order"] for item in items] == sorted(item["sort_order"] for item in items)


async def test_sport_types_hides_inactive(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    code = f"INACTIVE_{uuid4().hex[:8]}"
    db_session.add(
        SportTypeORM(
            id=uuid4(),
            code=code,
            name="Отключённый вид спорта",
            is_active=False,
            sort_order=999,
        )
    )
    await db_session.commit()

    response = await client.get("/api/v2/sport-types", params={"limit": 100})
    assert response.status_code == 200
    assert code not in {item["code"] for item in response.json()["items"]}


async def test_openapi_contains_event_paths(client: AsyncClient) -> None:
    response = await client.get("/openapi.json")
    assert response.status_code == 200, response.text
    paths = response.json()["paths"]
    assert "/api/v2/events" in paths
    assert "/api/v2/events/{event_id}" in paths
    assert "/api/v2/sport-types" in paths


async def test_create_event_sets_author_and_defaults(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    create_event,
) -> None:
    event = await create_event(name="Лёгкая атлетика: интервалы")
    assert event["author_id"] == registered_user["id"]
    assert event["author_username"] == registered_user["username"]
    assert event["participants_count"] == 0
    assert event["distance_km"] is None
    assert event["access_type"] == "OPEN"
    assert event["sport_type_code"] == "ATHLETICS"
    assert event["created_at"].endswith("Z")
    assert event["updated_at"].endswith("Z")


async def test_create_event_requires_auth(
    client: AsyncClient,
    sport_type_ids: dict[str, str],
) -> None:
    response = await client.post(
        "/api/v2/events",
        json=_event_payload(sport_type_ids["ATHLETICS"]),
    )
    assert response.status_code == 401
    assert response.json()["error_code"] == "NOT_AUTHENTICATED"


async def test_create_event_rejects_author_in_body(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    sport_type_ids: dict[str, str],
) -> None:
    payload = _event_payload(sport_type_ids["ATHLETICS"])
    payload["author_id"] = registered_user["id"]
    response = await client.post("/api/v2/events", headers=auth_headers, json=payload)
    assert response.status_code == 422
    assert response.json()["error_code"] == "VALIDATION_ERROR"


async def test_create_event_validates_fields(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sport_type_ids: dict[str, str],
    db_session: AsyncSession,
) -> None:
    now = now_utc()
    sport_type_id = sport_type_ids["ATHLETICS"]

    invalid_range = _event_payload(
        sport_type_id,
        starts_at=_iso(now + timedelta(hours=2)),
        ends_at=_iso(now + timedelta(hours=1)),
    )
    response = await client.post("/api/v2/events", headers=auth_headers, json=invalid_range)
    assert response.status_code == 422

    invalid_zone = _event_payload(sport_type_id, time_zone="Mars/Olympus")
    response = await client.post("/api/v2/events", headers=auth_headers, json=invalid_zone)
    assert response.status_code == 422
    assert response.json()["error_code"] == "INVALID_TIME_ZONE"

    invalid_coordinates = _event_payload(sport_type_id, latitude=91)
    response = await client.post(
        "/api/v2/events",
        headers=auth_headers,
        json=invalid_coordinates,
    )
    assert response.status_code == 422

    unknown_sport = _event_payload(str(uuid4()))
    response = await client.post("/api/v2/events", headers=auth_headers, json=unknown_sport)
    assert response.status_code == 404
    assert response.json()["error_code"] == "SPORT_TYPE_NOT_FOUND"

    inactive = SportTypeORM(
        id=uuid4(),
        code=f"INACTIVE_{uuid4().hex[:8]}",
        name="Отключённый вид спорта",
        is_active=False,
        sort_order=999,
    )
    db_session.add(inactive)
    await db_session.commit()
    inactive_event = _event_payload(str(inactive.id))
    response = await client.post(
        "/api/v2/events",
        headers=auth_headers,
        json=inactive_event,
    )
    assert response.status_code == 404
    assert response.json()["error_code"] == "SPORT_TYPE_NOT_FOUND"


async def test_get_event_is_public(
    client: AsyncClient,
    create_event,
) -> None:
    created = await create_event()
    response = await client.get(f"/api/v2/events/{created['id']}")
    assert response.status_code == 200, response.text
    assert response.json()["id"] == created["id"]

    missing = await client.get(f"/api/v2/events/{uuid4()}")
    assert missing.status_code == 404
    assert missing.json()["error_code"] == "EVENT_NOT_FOUND"


async def test_update_event_partial_and_clear_nullable(
    client: AsyncClient,
    auth_headers: dict[str, str],
    create_event,
) -> None:
    created = await create_event(name="Исходное имя")
    response = await client.patch(
        f"/api/v2/events/{created['id']}",
        headers=auth_headers,
        json={
            "name": "Новое имя",
            "equipment": None,
            "max_participants": None,
            "place_name": "Парк",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["name"] == "Новое имя"
    assert body["description"] == created["description"]
    assert body["equipment"] is None
    assert body["max_participants"] is None
    assert body["place_name"] == "Парк"

    required_null = await client.patch(
        f"/api/v2/events/{created['id']}",
        headers=auth_headers,
        json={"name": None},
    )
    assert required_null.status_code == 422
    assert required_null.json()["error_code"] == "VALIDATION_ERROR"

    author_update = await client.patch(
        f"/api/v2/events/{created['id']}",
        headers=auth_headers,
        json={"author_id": str(uuid4())},
    )
    assert author_update.status_code == 422


async def test_update_event_all_editable_fields(
    client: AsyncClient,
    auth_headers: dict[str, str],
    create_event,
    sport_type_ids: dict[str, str],
) -> None:
    created = await create_event()
    now = now_utc()
    starts_at = now + timedelta(days=3)
    ends_at = now + timedelta(days=3, hours=2)
    payload = EventPayloadFactory.build(
        name="Обновлённое событие",
        description="Новое описание",
        sport_type_id=sport_type_ids["WALKING"],
        access_type="COMPETITION",
        starts_at=_iso(starts_at),
        ends_at=_iso(ends_at),
        time_zone="Asia/Yekaterinburg",
        place_name="Набережная",
        address="Казань, Набережная улица, 2",
        latitude=55.7963,
        longitude=49.1088,
        equipment="Трек-палки",
        restrictions="Только для подготовленных участников",
        max_participants=5,
    )
    response = await client.patch(
        f"/api/v2/events/{created['id']}",
        headers=auth_headers,
        json=payload,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    for field, value in payload.items():
        assert body[field] == value
    assert body["sport_type_code"] == "WALKING"
    assert body["author_id"] == created["author_id"]

    no_change = await client.patch(
        f"/api/v2/events/{created['id']}",
        headers=auth_headers,
        json={},
    )
    assert no_change.status_code == 200
    assert no_change.json()["name"] == payload["name"]

    invalid_range = await client.patch(
        f"/api/v2/events/{created['id']}",
        headers=auth_headers,
        json={
            "starts_at": _iso(starts_at),
            "ends_at": _iso(starts_at - timedelta(hours=1)),
        },
    )
    assert invalid_range.status_code == 422

    unknown_sport = await client.patch(
        f"/api/v2/events/{created['id']}",
        headers=auth_headers,
        json={"sport_type_id": str(uuid4())},
    )
    assert unknown_sport.status_code == 404
    assert unknown_sport.json()["error_code"] == "SPORT_TYPE_NOT_FOUND"

    missing = await client.patch(
        f"/api/v2/events/{uuid4()}",
        headers=auth_headers,
        json={"name": "Несуществующее"},
    )
    assert missing.status_code == 404
    assert missing.json()["error_code"] == "EVENT_NOT_FOUND"


async def test_update_and_delete_event_are_author_only(
    client: AsyncClient,
    second_user: tuple[dict[str, object], dict[str, str]],
    create_event,
) -> None:
    _, second_headers = second_user
    created = await create_event()

    patch_response = await client.patch(
        f"/api/v2/events/{created['id']}",
        headers=second_headers,
        json={"name": "Чужое изменение"},
    )
    assert patch_response.status_code == 403
    assert patch_response.json()["error_code"] == "FORBIDDEN"

    delete_response = await client.delete(
        f"/api/v2/events/{created['id']}",
        headers=second_headers,
    )
    assert delete_response.status_code == 403
    assert delete_response.json()["error_code"] == "FORBIDDEN"


async def test_delete_event_cascades_participants(
    client: AsyncClient,
    auth_headers: dict[str, str],
    second_user: tuple[dict[str, object], dict[str, str]],
    create_event,
    db_session: AsyncSession,
) -> None:
    _, second_headers = second_user
    created = await create_event()
    joined = await client.post(
        f"/api/v2/events/{created['id']}/participants",
        headers=second_headers,
    )
    assert joined.status_code == 201, joined.text

    response = await client.delete(
        f"/api/v2/events/{created['id']}",
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["message"]

    missing = await client.get(f"/api/v2/events/{created['id']}")
    assert missing.status_code == 404

    participants = await db_session.execute(
        select(EventParticipantORM).where(EventParticipantORM.event_id == UUID(str(created["id"])))
    )
    assert participants.scalars().all() == []


async def test_delete_missing_event_returns_not_found(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    response = await client.delete(
        f"/api/v2/events/{uuid4()}",
        headers=auth_headers,
    )
    assert response.status_code == 404
    assert response.json()["error_code"] == "EVENT_NOT_FOUND"


async def test_list_events_default_upcoming_and_explicit_time(
    client: AsyncClient,
    registered_user: dict[str, object],
    create_event,
) -> None:
    now = now_utc()
    past = await create_event(
        name="Прошлое событие",
        starts_at=_iso(now - timedelta(hours=3)),
        ends_at=_iso(now - timedelta(hours=2)),
    )
    future = await create_event(
        name="Будущее событие",
        starts_at=_iso(now + timedelta(days=2)),
        ends_at=_iso(now + timedelta(days=2, hours=1)),
    )
    params = {
        "author_id": registered_user["id"],
        "limit": 100,
    }
    default = await client.get("/api/v2/events", params=params)
    assert default.status_code == 200, default.text
    default_ids = {item["id"] for item in default.json()["items"]}
    assert past["id"] not in default_ids
    assert future["id"] in default_ids

    explicit = await client.get(
        "/api/v2/events",
        params={**params, "time_to": _iso(now + timedelta(days=3))},
    )
    assert explicit.status_code == 200, explicit.text
    explicit_ids = {item["id"] for item in explicit.json()["items"]}
    assert past["id"] in explicit_ids
    assert future["id"] in explicit_ids

    only_past = await client.get(
        "/api/v2/events",
        params={
            **params,
            "time_from": _iso(now - timedelta(hours=4)),
            "time_to": _iso(now + timedelta(hours=1)),
        },
    )
    assert only_past.status_code == 200, only_past.text
    assert {item["id"] for item in only_past.json()["items"]} == {past["id"]}

    invalid_time = await client.get(
        "/api/v2/events",
        params={
            "time_from": _iso(now + timedelta(hours=2)),
            "time_to": _iso(now + timedelta(hours=1)),
        },
    )
    assert invalid_time.status_code == 422

    invalid_access = await client.get(
        "/api/v2/events",
        params={"access_type": "UNKNOWN"},
    )
    assert invalid_access.status_code == 422

    invalid_radius = await client.get(
        "/api/v2/events",
        params={"latitude": 55.7558, "longitude": 37.6173, "radius_km": 501},
    )
    assert invalid_radius.status_code == 422


async def test_search_and_filters(
    client: AsyncClient,
    registered_user: dict[str, object],
    create_event,
    sport_type_ids: dict[str, str],
) -> None:
    token = uuid4().hex[:6]
    percent_name = f"Утренняя пробежка 100% {token}"
    walk_name = f"Вечерняя прогулка {token}"
    thousand_name = f"Забег 1000 метров {token}"
    first = await create_event(
        name=percent_name,
        access_type="OPEN",
        sport_type_id=sport_type_ids["ATHLETICS"],
    )
    second = await create_event(
        name=walk_name,
        access_type="PARTNER_SEARCH",
        sport_type_id=sport_type_ids["WALKING"],
    )
    third = await create_event(
        name=thousand_name,
        access_type="OPEN",
        sport_type_id=sport_type_ids["ATHLETICS"],
    )
    scope = {"author_id": registered_user["id"], "limit": 100}

    by_text = await client.get(
        "/api/v2/events",
        params={**scope, "q": percent_name.upper()},
    )
    assert by_text.status_code == 200, by_text.text
    assert {item["id"] for item in by_text.json()["items"]} == {first["id"]}

    by_percent = await client.get(
        "/api/v2/events",
        params={**scope, "q": "100%"},
    )
    assert {item["id"] for item in by_percent.json()["items"]} == {first["id"]}

    by_access = await client.get(
        "/api/v2/events",
        params={**scope, "access_type": "PARTNER_SEARCH"},
    )
    assert {item["id"] for item in by_access.json()["items"]} == {second["id"]}

    by_sport = await client.get(
        "/api/v2/events",
        params={**scope, "sport_type_id": sport_type_ids["WALKING"]},
    )
    assert {item["id"] for item in by_sport.json()["items"]} == {second["id"]}

    combined = await client.get(
        "/api/v2/events",
        params={
            **scope,
            "sport_type_id": sport_type_ids["ATHLETICS"],
            "q": "пробежка",
        },
    )
    assert {item["id"] for item in combined.json()["items"]} == {first["id"]}
    assert third["id"] not in {item["id"] for item in combined.json()["items"]}


async def test_geo_filter_and_distance(
    client: AsyncClient,
    registered_user: dict[str, object],
    create_event,
) -> None:
    near = await create_event(
        name="Рядом",
        latitude=55.7558,
        longitude=37.6173,
    )
    far = await create_event(
        name="Далеко",
        latitude=59.9343,
        longitude=30.3351,
    )
    response = await client.get(
        "/api/v2/events",
        params={
            "author_id": registered_user["id"],
            "latitude": 55.7558,
            "longitude": 37.6173,
            "radius_km": 20,
            "limit": 100,
        },
    )
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert [item["id"] for item in items] == [near["id"]]
    assert items[0]["distance_km"] is not None
    assert items[0]["distance_km"] < 20
    assert far["id"] not in {item["id"] for item in items}

    partial = await client.get(
        "/api/v2/events",
        params={"latitude": 55.7558, "longitude": 37.6173},
    )
    assert partial.status_code == 422
    assert partial.json()["error_code"] == "VALIDATION_ERROR"


async def test_bbox_filter_returns_events_inside_rectangle(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    create_event,
) -> None:
    inside = await create_event(
        name="Внутри bbox",
        latitude=55.75,
        longitude=37.61,
    )
    outside = await create_event(
        name="Снаружи bbox",
        latitude=59.93,
        longitude=30.33,
    )
    scope = {
        "author_id": registered_user["id"],
        "min_latitude": 55.5,
        "min_longitude": 37.3,
        "max_latitude": 56.0,
        "max_longitude": 37.8,
        "limit": 100,
    }
    response = await client.get("/api/v2/events", params=scope)
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert [item["id"] for item in items] == [inside["id"]]
    assert outside["id"] not in {item["id"] for item in items}
    assert items[0]["distance_km"] is None

    moved = await client.patch(
        f"/api/v2/events/{inside['id']}",
        headers=auth_headers,
        json={"latitude": 59.93, "longitude": 30.33},
    )
    assert moved.status_code == 200, moved.text
    after_move = await client.get("/api/v2/events", params=scope)
    assert after_move.status_code == 200
    assert after_move.json()["items"] == []

    partial = await client.get(
        "/api/v2/events",
        params={"min_latitude": 55.5, "min_longitude": 37.3},
    )
    assert partial.status_code == 422

    both_filters = await client.get(
        "/api/v2/events",
        params={
            **scope,
            "latitude": 55.75,
            "longitude": 37.61,
            "radius_km": 20,
        },
    )
    assert both_filters.status_code == 422

    inverted = await client.get(
        "/api/v2/events",
        params={
            **scope,
            "min_latitude": 56.0,
            "max_latitude": 55.5,
        },
    )
    assert inverted.status_code == 422


async def test_event_pagination_and_invalid_cursor(
    client: AsyncClient,
    registered_user: dict[str, object],
    create_event,
) -> None:
    base = now_utc() + timedelta(days=10)
    created: list[dict[str, object]] = []
    for index in range(3):
        created.append(
            await create_event(
                name=f"Событие {index}",
                starts_at=_iso(base + timedelta(hours=index)),
                ends_at=_iso(base + timedelta(hours=index, minutes=30)),
            )
        )
    params = {
        "author_id": registered_user["id"],
        "limit": 2,
    }
    first = await client.get("/api/v2/events", params=params)
    assert first.status_code == 200, first.text
    first_body = first.json()
    assert len(first_body["items"]) == 2
    assert first_body["has_more"] is True
    assert first_body["next_cursor"]

    second = await client.get(
        "/api/v2/events",
        params={**params, "cursor": first_body["next_cursor"]},
    )
    assert second.status_code == 200, second.text
    second_body = second.json()
    assert len(second_body["items"]) == 1
    assert second_body["has_more"] is False
    assert second_body["next_cursor"] is None
    ids = [item["id"] for item in first_body["items"] + second_body["items"]]
    assert ids == [item["id"] for item in created]

    invalid_cursor = await client.get(
        "/api/v2/events",
        params={**params, "cursor": "not-a-cursor"},
    )
    assert invalid_cursor.status_code == 400
    assert invalid_cursor.json()["error_code"] == "INVALID_CURSOR"

    too_large = await client.get("/api/v2/events", params={"limit": 101})
    assert too_large.status_code == 422


async def test_join_leave_and_capacity(
    client: AsyncClient,
    second_user: tuple[dict[str, object], dict[str, str]],
    third_user: tuple[dict[str, object], dict[str, str]],
    create_event,
) -> None:
    second_profile, second_headers = second_user
    _, third_headers = third_user
    created = await create_event(max_participants=1)
    event_id = created["id"]
    assert created["participants_count"] == 0

    unauthorized = await client.post(f"/api/v2/events/{event_id}/participants")
    assert unauthorized.status_code == 401

    first = await client.post(
        f"/api/v2/events/{event_id}/participants",
        headers=second_headers,
    )
    assert first.status_code == 201, first.text
    assert first.json()["participants_count"] == 1
    assert first.json()["status"] == "GOING"

    repeat = await client.post(
        f"/api/v2/events/{event_id}/participants",
        headers=second_headers,
    )
    assert repeat.status_code == 200, repeat.text
    assert repeat.json()["participants_count"] == 1

    full = await client.post(
        f"/api/v2/events/{event_id}/participants",
        headers=third_headers,
    )
    assert full.status_code == 409
    assert full.json()["error_code"] == "EVENT_FULL"
    assert full.json()["details"] == {"max_participants": 1}
    assert full.json()["trace_id"]

    repeat_after_full = await client.post(
        f"/api/v2/events/{event_id}/participants",
        headers=second_headers,
    )
    assert repeat_after_full.status_code == 200
    assert repeat_after_full.json()["participants_count"] == 1

    participants = await client.get(
        f"/api/v2/events/{event_id}/participants",
        headers=second_headers,
    )
    assert participants.status_code == 200, participants.text
    assert participants.json()["items"][0]["user_id"] == second_profile["id"]
    assert participants.json()["items"][0]["username"] == second_profile["username"]

    anonymous_participants = await client.get(f"/api/v2/events/{event_id}/participants")
    assert anonymous_participants.status_code == 401

    left = await client.delete(
        f"/api/v2/events/{event_id}/participants/me",
        headers=second_headers,
    )
    assert left.status_code == 200, left.text
    assert left.json()["status"] == "CANCELLED"
    assert left.json()["participants_count"] == 0

    after_leave = await client.get(
        f"/api/v2/events/{event_id}/participants",
        headers=second_headers,
    )
    assert after_leave.json()["items"] == []

    third = await client.post(
        f"/api/v2/events/{event_id}/participants",
        headers=third_headers,
    )
    assert third.status_code == 201, third.text
    assert third.json()["participants_count"] == 1


async def test_rejoin_after_cancellation(
    client: AsyncClient,
    second_user: tuple[dict[str, object], dict[str, str]],
    create_event,
) -> None:
    _, second_headers = second_user
    created = await create_event(max_participants=2)
    event_id = created["id"]
    joined = await client.post(
        f"/api/v2/events/{event_id}/participants",
        headers=second_headers,
    )
    assert joined.status_code == 201
    created_at = joined.json()["created_at"]
    left = await client.delete(
        f"/api/v2/events/{event_id}/participants/me",
        headers=second_headers,
    )
    assert left.status_code == 200
    rejoined = await client.post(
        f"/api/v2/events/{event_id}/participants",
        headers=second_headers,
    )
    assert rejoined.status_code == 200, rejoined.text
    assert rejoined.json()["status"] == "GOING"
    assert rejoined.json()["created_at"] == created_at
    assert rejoined.json()["participants_count"] == 1


async def test_update_capacity_conflict(
    client: AsyncClient,
    auth_headers: dict[str, str],
    second_user: tuple[dict[str, object], dict[str, str]],
    third_user: tuple[dict[str, object], dict[str, str]],
    create_event,
) -> None:
    _, second_headers = second_user
    _, third_headers = third_user
    created = await create_event(max_participants=2)
    event_id = created["id"]
    for headers in (second_headers, third_headers):
        joined = await client.post(
            f"/api/v2/events/{event_id}/participants",
            headers=headers,
        )
        assert joined.status_code == 201, joined.text

    response = await client.patch(
        f"/api/v2/events/{event_id}",
        headers=auth_headers,
        json={"max_participants": 1},
    )
    assert response.status_code == 409
    assert response.json()["error_code"] == "EVENT_CAPACITY_CONFLICT"
    assert response.json()["details"] == {"participants_count": 2}


async def test_join_and_leave_after_event_end(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    second_user: tuple[dict[str, object], dict[str, str]],
    create_event,
    db_session: AsyncSession,
) -> None:
    second_profile, second_headers = second_user
    now = now_utc()
    created = await create_event(
        starts_at=_iso(now - timedelta(hours=3)),
        ends_at=_iso(now - timedelta(hours=2)),
    )
    event_id = created["id"]
    join = await client.post(
        f"/api/v2/events/{event_id}/participants",
        headers=second_headers,
    )
    assert join.status_code == 409
    assert join.json()["error_code"] == "EVENT_ENDED"

    participant = EventParticipantORM(
        id=uuid4(),
        event_id=UUID(str(event_id)),
        user_id=UUID(str(registered_user["id"])),
        status="GOING",
        created_at=now,
        updated_at=now,
    )
    db_session.add(participant)
    await db_session.commit()

    second_participant = EventParticipantORM(
        id=uuid4(),
        event_id=UUID(str(event_id)),
        user_id=UUID(str(second_profile["id"])),
        status="GOING",
        created_at=now,
        updated_at=now,
    )
    db_session.add(second_participant)
    await db_session.commit()

    active_after_end = await client.post(
        f"/api/v2/events/{event_id}/participants",
        headers=second_headers,
    )
    assert active_after_end.status_code == 200
    assert active_after_end.json()["status"] == "GOING"

    leave = await client.delete(
        f"/api/v2/events/{event_id}/participants/me",
        headers=auth_headers,
    )
    assert leave.status_code == 409
    assert leave.json()["error_code"] == "EVENT_ENDED"


async def test_leave_without_participation_and_missing_event(
    client: AsyncClient,
    second_user: tuple[dict[str, object], dict[str, str]],
    create_event,
) -> None:
    _, second_headers = second_user
    created = await create_event()
    leave = await client.delete(
        f"/api/v2/events/{created['id']}/participants/me",
        headers=second_headers,
    )
    assert leave.status_code == 404
    assert leave.json()["error_code"] == "PARTICIPATION_NOT_FOUND"

    missing_event = await client.delete(
        f"/api/v2/events/{uuid4()}/participants/me",
        headers=second_headers,
    )
    assert missing_event.status_code == 404
    assert missing_event.json()["error_code"] == "EVENT_NOT_FOUND"

    missing_participants = await client.get(
        f"/api/v2/events/{uuid4()}/participants",
        headers=second_headers,
    )
    assert missing_participants.status_code == 404
    assert missing_participants.json()["error_code"] == "EVENT_NOT_FOUND"


async def test_participants_pagination(
    client: AsyncClient,
    second_user: tuple[dict[str, object], dict[str, str]],
    third_user: tuple[dict[str, object], dict[str, str]],
    create_event,
) -> None:
    second_profile, second_headers = second_user
    third_profile, third_headers = third_user
    created = await create_event(max_participants=5)
    event_id = created["id"]
    for headers in (second_headers, third_headers):
        joined = await client.post(
            f"/api/v2/events/{event_id}/participants",
            headers=headers,
        )
        assert joined.status_code == 201, joined.text

    first = await client.get(
        f"/api/v2/events/{event_id}/participants",
        headers=second_headers,
        params={"limit": 1},
    )
    assert first.status_code == 200, first.text
    first_body = first.json()
    assert len(first_body["items"]) == 1
    assert first_body["has_more"] is True
    assert first_body["next_cursor"]

    second = await client.get(
        f"/api/v2/events/{event_id}/participants",
        headers=second_headers,
        params={"limit": 1, "cursor": first_body["next_cursor"]},
    )
    assert second.status_code == 200, second.text
    second_body = second.json()
    assert len(second_body["items"]) == 1
    assert second_body["has_more"] is False
    assert second_body["next_cursor"] is None
    user_ids = {
        first_body["items"][0]["user_id"],
        second_body["items"][0]["user_id"],
    }
    assert user_ids == {second_profile["id"], third_profile["id"]}

    invalid_cursor = await client.get(
        f"/api/v2/events/{event_id}/participants",
        headers=second_headers,
        params={"cursor": "not-a-cursor"},
    )
    assert invalid_cursor.status_code == 400
    assert invalid_cursor.json()["error_code"] == "INVALID_CURSOR"


class RecordingLogger:
    def __init__(self) -> None:
        self.entries: list[tuple[str, dict[str, object]]] = []

    def info(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def warning(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def error(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))


async def test_event_workflow_logs_without_payload(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sport_type_ids: dict[str, str],
    monkeypatch,
) -> None:
    recorder = RecordingLogger()
    monkeypatch.setattr(dependencies_module, "logger", recorder)
    monkeypatch.setattr(event_repository_module, "logger", recorder)

    event_name = f"Секретное событие {uuid4().hex[:6]}"
    payload = _event_payload(
        sport_type_ids["ATHLETICS"],
        name=event_name,
        description="Секретное описание",
    )
    created = await client.post(
        "/api/v2/events",
        headers=auth_headers,
        json=payload,
    )
    assert created.status_code == 201, created.text

    listed = await client.get(
        "/api/v2/events",
        params={"q": event_name, "limit": 1},
    )
    assert listed.status_code == 200, listed.text

    bbox_list = await client.get(
        "/api/v2/events",
        params={
            "min_latitude": 55.5,
            "min_longitude": 37.3,
            "max_latitude": 56.0,
            "max_longitude": 37.8,
            "limit": 1,
        },
    )
    assert bbox_list.status_code == 200, bbox_list.text

    participants = await client.get(
        f"/api/v2/events/{created.json()['id']}/participants",
        headers=auth_headers,
    )
    assert participants.status_code == 200, participants.text

    event_types = [event for event, _ in recorder.entries]
    assert "create_event.entering" in event_types
    assert "create_event.completed" in event_types
    assert "event_repository.add.entering" in event_types
    assert "event_repository.add.completed" in event_types
    assert "list_events.entering" in event_types
    assert "list_events.completed" in event_types
    assert "event_repository.list_events.entering" in event_types
    assert "list_event_participants.entering" in event_types
    assert "list_event_participants.completed" in event_types
    assert event_types.index("create_event.entering") < event_types.index("create_event.completed")
    assert event_types.index("list_event_participants.entering") < event_types.index(
        "list_event_participants.completed"
    )
    assert any(
        fields.get("has_bbox_filter") is True
        for event, fields in recorder.entries
        if event == "list_events.entering"
    )

    forbidden_keys = {
        "q",
        "name",
        "description",
        "place_name",
        "address",
        "equipment",
        "restrictions",
        "latitude",
        "longitude",
        "min_latitude",
        "min_longitude",
        "max_latitude",
        "max_longitude",
        "cursor",
    }
    for _, fields in recorder.entries:
        assert forbidden_keys.isdisjoint(fields.keys())


async def test_list_events_sort_orders_and_cursor_binding(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    create_event,
) -> None:
    now = now_utc()
    late = await create_event(
        name="Позднее событие",
        starts_at=_iso(now + timedelta(days=3)),
        ends_at=_iso(now + timedelta(days=3, hours=1)),
    )
    early = await create_event(
        name="Раннее событие",
        starts_at=_iso(now + timedelta(days=1)),
        ends_at=_iso(now + timedelta(days=1, hours=1)),
    )
    params = {"author_id": registered_user["id"], "limit": 100}

    default = await client.get("/api/v2/events", params=params)
    assert default.status_code == 200, default.text
    assert [item["id"] for item in default.json()["items"]] == [early["id"], late["id"]]

    asc = await client.get(
        "/api/v2/events",
        params={**params, "sort": "starts_at", "order": "asc"},
    )
    desc = await client.get(
        "/api/v2/events",
        params={**params, "sort": "starts_at", "order": "desc"},
    )
    assert [item["id"] for item in asc.json()["items"]] == [early["id"], late["id"]]
    assert [item["id"] for item in desc.json()["items"]] == [late["id"], early["id"]]

    created_asc = await client.get(
        "/api/v2/events",
        params={**params, "sort": "created_at", "order": "asc"},
    )
    expected_created = sorted(
        [early, late],
        key=lambda event: (event["created_at"], event["id"]),
    )
    assert [item["id"] for item in created_asc.json()["items"]] == [
        item["id"] for item in expected_created
    ]

    first = await client.get(
        "/api/v2/events",
        params={**params, "sort": "starts_at", "order": "asc", "limit": 1},
    )
    assert first.status_code == 200, first.text
    mismatch = await client.get(
        "/api/v2/events",
        params={
            **params,
            "sort": "starts_at",
            "order": "desc",
            "limit": 1,
            "cursor": first.json()["next_cursor"],
        },
    )
    assert mismatch.status_code == 400
    assert mismatch.json()["error_code"] == "INVALID_CURSOR"

    changed_filter = await client.get(
        "/api/v2/events",
        params={
            **params,
            "q": "Раннее событие",
            "sort": "starts_at",
            "order": "asc",
            "limit": 1,
            "cursor": first.json()["next_cursor"],
        },
    )
    assert changed_filter.status_code == 400
    assert changed_filter.json()["error_code"] == "INVALID_CURSOR"


async def test_search_escapes_underscore_like_wildcard(
    client: AsyncClient,
    registered_user: dict[str, object],
    create_event,
) -> None:
    token = uuid4().hex[:6]
    literal = await create_event(name=f"Забег_{token}")
    wildcard = await create_event(name=f"ЗабегX{token}")
    scope = {"author_id": registered_user["id"], "limit": 100}

    response = await client.get("/api/v2/events", params={**scope, "q": "_"})
    assert response.status_code == 200, response.text
    assert {item["id"] for item in response.json()["items"]} == {literal["id"]}
    assert wildcard["id"] not in {item["id"] for item in response.json()["items"]}


async def test_list_events_unknown_or_inactive_sport_type_returns_empty_page(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    inactive_sport_type = SportTypeORM(
        id=uuid4(),
        code=f"INACTIVE_{uuid4().hex[:8]}",
        name="Отключённый вид спорта",
        is_active=False,
        sort_order=999,
    )
    db_session.add(inactive_sport_type)
    await db_session.commit()

    for sport_type_id in (uuid4(), inactive_sport_type.id):
        response = await client.get(
            "/api/v2/events",
            params={"sport_type_id": str(sport_type_id), "limit": 100},
        )
        assert response.status_code == 200, response.text
        assert response.json() == {
            "items": [],
            "next_cursor": None,
            "has_more": False,
        }


async def test_anonymous_update_and_delete_event_are_unauthorized(
    client: AsyncClient,
    create_event,
) -> None:
    event = await create_event()
    patch = await client.patch(
        f"/api/v2/events/{event['id']}",
        json={"name": "Анонимное изменение"},
    )
    assert patch.status_code == 401
    assert patch.json()["error_code"] == "NOT_AUTHENTICATED"

    delete = await client.delete(f"/api/v2/events/{event['id']}")
    assert delete.status_code == 401
    assert delete.json()["error_code"] == "NOT_AUTHENTICATED"

    still_there = await client.get(f"/api/v2/events/{event['id']}")
    assert still_there.status_code == 200


async def test_author_can_join_own_event_without_autoparticipation(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    create_event,
) -> None:
    event = await create_event()
    assert event["participants_count"] == 0

    join = await client.post(
        f"/api/v2/events/{event['id']}/participants",
        headers=auth_headers,
    )
    assert join.status_code == 201, join.text
    body = join.json()
    assert body["user_id"] == registered_user["id"]
    assert body["status"] == "GOING"
    assert body["participants_count"] == 1

    repeat = await client.post(
        f"/api/v2/events/{event['id']}/participants",
        headers=auth_headers,
    )
    assert repeat.status_code == 200, repeat.text
    assert repeat.json()["participants_count"] == 1


async def test_event_with_null_capacity_has_no_participant_limit(
    client: AsyncClient,
    auth_headers: dict[str, str],
    second_user: tuple[dict[str, object], dict[str, str]],
    third_user: tuple[dict[str, object], dict[str, str]],
    create_event,
) -> None:
    _, second_headers = second_user
    _, third_headers = third_user
    event = await create_event(max_participants=None)
    assert event["max_participants"] is None

    for headers in (auth_headers, second_headers, third_headers):
        joined = await client.post(
            f"/api/v2/events/{event['id']}/participants",
            headers=headers,
        )
        assert joined.status_code == 201, joined.text

    participants = await client.get(
        f"/api/v2/events/{event['id']}/participants",
        headers=auth_headers,
        params={"limit": 100},
    )
    assert participants.status_code == 200, participants.text
    assert len(participants.json()["items"]) == 3
    assert {item["status"] for item in participants.json()["items"]} == {"GOING"}


async def test_get_finished_event_by_id(
    client: AsyncClient,
    create_event,
) -> None:
    now = now_utc()
    event = await create_event(
        starts_at=_iso(now - timedelta(days=2)),
        ends_at=_iso(now - timedelta(days=1)),
    )
    fetched = await client.get(f"/api/v2/events/{event['id']}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["id"] == event["id"]
    assert fetched.json()["ends_at"] == event["ends_at"]


async def test_list_events_time_filter_boundaries(
    client: AsyncClient,
    registered_user: dict[str, object],
    create_event,
) -> None:
    now = now_utc()
    starts_at = now - timedelta(days=2)
    ends_at = now - timedelta(days=1)
    event = await create_event(
        starts_at=_iso(starts_at),
        ends_at=_iso(ends_at),
    )
    scope = {"author_id": registered_user["id"], "limit": 100}

    async def _listed_ids(**params: object) -> set[str]:
        response = await client.get("/api/v2/events", params={**scope, **params})
        assert response.status_code == 200, response.text
        return {item["id"] for item in response.json()["items"]}

    assert event["id"] not in await _listed_ids()
    assert event["id"] not in await _listed_ids(time_to=_iso(starts_at))
    assert event["id"] in await _listed_ids(time_to=_iso(starts_at + timedelta(seconds=1)))
    assert event["id"] not in await _listed_ids(time_from=_iso(ends_at))
    assert event["id"] in await _listed_ids(time_from=_iso(ends_at - timedelta(seconds=1)))
    assert event["id"] in await _listed_ids(
        time_from=_iso(starts_at - timedelta(hours=1)),
        time_to=_iso(ends_at + timedelta(hours=1)),
    )

    invalid = await client.get(
        "/api/v2/events",
        params={
            **scope,
            "time_from": _iso(ends_at),
            "time_to": _iso(starts_at),
        },
    )
    assert invalid.status_code == 422
    assert invalid.json()["error_code"] == "VALIDATION_ERROR"


async def test_event_mutation_and_participation_logs_without_payload(
    client: AsyncClient,
    auth_headers: dict[str, str],
    second_user: tuple[dict[str, object], dict[str, str]],
    sport_type_ids: dict[str, str],
    monkeypatch,
) -> None:
    recorder = RecordingLogger()
    monkeypatch.setattr(dependencies_module, "logger", recorder)
    monkeypatch.setattr(event_repository_module, "logger", recorder)

    payload = _event_payload(
        sport_type_ids["ATHLETICS"],
        name=f"Секретное событие {uuid4().hex[:6]}",
        description="Секретное описание",
        place_name="Секретное место",
        address="Секретный адрес, 1",
    )
    created = await client.post("/api/v2/events", headers=auth_headers, json=payload)
    assert created.status_code == 201, created.text
    event_id = created.json()["id"]
    _, second_headers = second_user

    updated = await client.patch(
        f"/api/v2/events/{event_id}",
        headers=auth_headers,
        json={"name": f"Обновлённое событие {uuid4().hex[:6]}"},
    )
    assert updated.status_code == 200, updated.text
    joined = await client.post(
        f"/api/v2/events/{event_id}/participants",
        headers=second_headers,
    )
    assert joined.status_code == 201, joined.text
    participants = await client.get(
        f"/api/v2/events/{event_id}/participants",
        headers=auth_headers,
    )
    assert participants.status_code == 200, participants.text
    left = await client.delete(
        f"/api/v2/events/{event_id}/participants/me",
        headers=second_headers,
    )
    assert left.status_code == 200, left.text
    deleted = await client.delete(
        f"/api/v2/events/{event_id}",
        headers=auth_headers,
    )
    assert deleted.status_code == 200, deleted.text

    event_types = [event for event, _ in recorder.entries]
    expected_events = (
        "update_event.entering",
        "update_event.completed",
        "event_repository.save.entering",
        "event_repository.save.completed",
        "join_event.entering",
        "join_event.completed",
        "event_repository.save_participant.entering",
        "event_repository.save_participant.completed",
        "list_event_participants.entering",
        "list_event_participants.completed",
        "leave_event.entering",
        "leave_event.completed",
        "delete_event.entering",
        "delete_event.completed",
        "event_repository.delete.entering",
        "event_repository.delete.completed",
    )
    for expected in expected_events:
        assert expected in event_types
    assert event_types.index("update_event.entering") < event_types.index("update_event.completed")
    assert event_types.index("join_event.entering") < event_types.index("join_event.completed")
    assert event_types.index("leave_event.entering") < event_types.index("leave_event.completed")
    assert event_types.index("delete_event.entering") < event_types.index("delete_event.completed")

    forbidden_keys = {
        "q",
        "name",
        "description",
        "place_name",
        "address",
        "equipment",
        "restrictions",
        "latitude",
        "longitude",
        "min_latitude",
        "min_longitude",
        "max_latitude",
        "max_longitude",
        "cursor",
    }
    for _, fields in recorder.entries:
        assert forbidden_keys.isdisjoint(fields.keys())


async def test_event_db_constraints_reject_invalid_rows(
    isolated_sessionmaker: async_sessionmaker[AsyncSession],
    registered_user: dict[str, object],
    sport_type_ids: dict[str, str],
) -> None:
    user_id = UUID(str(registered_user["id"]))
    sport_type_id = UUID(sport_type_ids["ATHLETICS"])
    now = now_utc()
    invalid_rows: list[dict[str, object]] = [
        {
            "name": "Нулевой максимум",
            "starts_at": now + timedelta(days=1),
            "ends_at": now + timedelta(days=1, hours=1),
            "max_participants": 0,
        },
        {
            "name": "Завершение раньше старта",
            "starts_at": now + timedelta(days=1, hours=1),
            "ends_at": now + timedelta(days=1),
            "max_participants": 10,
        },
        {
            "name": "Неверная доступность",
            "starts_at": now + timedelta(days=1),
            "ends_at": now + timedelta(days=1, hours=1),
            "max_participants": 10,
            "access_type": "UNKNOWN",
        },
    ]
    for row in invalid_rows:
        async with isolated_sessionmaker() as session:
            session.add(
                EventORM(
                    id=uuid4(),
                    author_id=user_id,
                    name=str(row["name"]),
                    description="Проверка ограничения БД",
                    sport_type_id=sport_type_id,
                    access_type=str(row.get("access_type", "OPEN")),
                    starts_at=row["starts_at"],  # type: ignore[arg-type]
                    ends_at=row["ends_at"],  # type: ignore[arg-type]
                    time_zone=None,
                    place_name=None,
                    address="Москва, Спортивная улица, 1",
                    latitude=55.7558,
                    longitude=37.6173,
                    location=WKTElement("POINT(37.6173 55.7558)", srid=4326),
                    equipment=None,
                    restrictions=None,
                    max_participants=row["max_participants"],  # type: ignore[arg-type]
                    community_id=None,
                )
            )
            with pytest.raises(IntegrityError):
                await session.flush()
            await session.rollback()


EVENT_FIELD_MAX_LENGTHS: tuple[tuple[str, int], ...] = (
    ("name", 150),
    ("description", 2000),
    ("time_zone", 64),
    ("place_name", 200),
    ("address", 500),
    ("equipment", 1000),
    ("restrictions", 1000),
)


async def test_event_field_limits_reject_overlong_values(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sport_type_ids: dict[str, str],
    create_event,
) -> None:
    created = await create_event()
    for field, limit in EVENT_FIELD_MAX_LENGTHS:
        overlong = "я" * (limit + 1)

        create_response = await client.post(
            "/api/v2/events",
            headers=auth_headers,
            json=_event_payload(sport_type_ids["ATHLETICS"], **{field: overlong}),
        )
        assert create_response.status_code == 422, (field, create_response.text)
        assert create_response.json()["error_code"] == "VALIDATION_ERROR"

        update_response = await client.patch(
            f"/api/v2/events/{created['id']}",
            headers=auth_headers,
            json={field: overlong},
        )
        assert update_response.status_code == 422, (field, update_response.text)
        assert update_response.json()["error_code"] == "VALIDATION_ERROR"


async def test_event_field_limits_accept_boundary_values(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sport_type_ids: dict[str, str],
) -> None:
    at_limit = {
        field: "я" * limit for field, limit in EVENT_FIELD_MAX_LENGTHS if field != "time_zone"
    }
    response = await client.post(
        "/api/v2/events",
        headers=auth_headers,
        json=_event_payload(sport_type_ids["ATHLETICS"], **at_limit),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    for field, value in at_limit.items():
        assert body[field] == value
