# Рейтинги: пользователи, города, регионы, республики и сообщества.

from datetime import timedelta
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import app.infrastructure.persistence.repositories.rating_repository as rating_repository_module
import app.presentation.api.dependencies as dependencies_module
from app.core.time import now_utc
from app.infrastructure.persistence.models import UserORM
from tests.integration.helpers import idempotent, iso, register_user


class RecordingLogger:
    def __init__(self) -> None:
        self.entries: list[tuple[str, dict[str, object]]] = []

    def info(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def warning(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def error(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))


async def _create_workout(
    client: AsyncClient,
    headers: dict[str, str],
    minutes: int,
    *,
    calories: int | None = None,
) -> dict[str, object]:
    payload: dict[str, object] = {
        "kind": "RUNNING",
        "started_at": iso(now_utc() - timedelta(hours=1)),
        "duration_minutes": minutes,
        "distance_km": 5.0,
    }
    if calories is not None:
        payload["calories"] = calories
    response = await client.post(
        "/api/v2/workouts",
        headers=idempotent(headers),
        json=payload,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_rating_scopes_positions_and_cursor(
    client: AsyncClient,
) -> None:
    alice, alice_headers = await register_user(
        client,
        country="Россия",
        region="Московская область",
        city="Москва",
    )
    bob, bob_headers = await register_user(
        client,
        country="Россия",
        region="Московская область",
        city="Москва",
    )
    carol, carol_headers = await register_user(
        client,
        country="Россия",
        republic="Татарстан",
        city="Казань",
    )
    await _create_workout(client, alice_headers, 60)
    await _create_workout(client, alice_headers, 30)
    await _create_workout(client, bob_headers, 50)
    await _create_workout(client, carol_headers, 120)

    global_first = await client.get(
        "/api/v2/ratings/leaderboard",
        params={"scope": "global", "limit": 2},
    )
    assert global_first.status_code == 200, global_first.text
    first_body = global_first.json()
    assert [(item["user_id"], item["score"], item["position"]) for item in first_body["items"]] == [
        (carol["id"], 120, 1),
        (alice["id"], 90, 2),
    ]
    assert first_body["has_more"] is True

    second = await client.get(
        "/api/v2/ratings/leaderboard",
        params={
            "scope": "global",
            "limit": 2,
            "cursor": first_body["next_cursor"],
        },
    )
    assert second.status_code == 200, second.text
    assert second.json()["items"][0]["user_id"] == bob["id"]

    mismatch = await client.get(
        "/api/v2/ratings/leaderboard",
        params={
            "scope": "city",
            "country": "Россия",
            "city": "Москва",
            "limit": 2,
            "cursor": first_body["next_cursor"],
        },
    )
    assert mismatch.status_code == 400
    assert mismatch.json()["error_code"] == "INVALID_CURSOR"

    city = await client.get(
        "/api/v2/ratings/leaderboard",
        params={
            "scope": "city",
            "country": "россия",
            "region": "московская область",
            "city": "москва",
        },
    )
    assert city.status_code == 200, city.text
    assert [item["user_id"] for item in city.json()["items"]] == [alice["id"], bob["id"]]

    region = await client.get(
        "/api/v2/ratings/leaderboard",
        params={
            "scope": "region",
            "country": "Россия",
            "region": "Московская область",
        },
    )
    assert region.status_code == 200, region.text
    assert [item["user_id"] for item in region.json()["items"]] == [alice["id"], bob["id"]]

    republic = await client.get(
        "/api/v2/ratings/leaderboard",
        params={
            "scope": "republic",
            "country": "Россия",
            "republic": "Татарстан",
        },
    )
    assert republic.status_code == 200, republic.text
    assert [item["user_id"] for item in republic.json()["items"]] == [carol["id"]]

    invalid_global = await client.get(
        "/api/v2/ratings/leaderboard",
        params={"scope": "global", "city": "Москва"},
    )
    assert invalid_global.status_code == 422

    alice_me = await client.get("/api/v2/ratings/me", headers=alice_headers)
    assert alice_me.status_code == 200, alice_me.text
    assert alice_me.json() == {
        "score": 90,
        "global_position": 2,
        "city_position": 1,
        "region_position": 1,
        "republic_position": None,
    }
    carol_me = await client.get("/api/v2/ratings/me", headers=carol_headers)
    assert carol_me.status_code == 200, carol_me.text
    assert carol_me.json()["global_position"] == 1
    assert carol_me.json()["republic_position"] == 1


async def test_community_rating_and_missing_community(
    client: AsyncClient,
) -> None:
    alice, alice_headers = await register_user(client)
    bob, bob_headers = await register_user(client)
    await _create_workout(client, alice_headers, 60)
    await _create_workout(client, bob_headers, 30)

    community_response = await client.post(
        "/api/v2/communities",
        headers=idempotent(alice_headers),
        json={"name": "Клуб", "kind": "GROUP"},
    )
    assert community_response.status_code == 201, community_response.text
    community = community_response.json()
    joined = await client.post(
        f"/api/v2/communities/{community['id']}/members",
        headers=bob_headers,
    )
    assert joined.status_code == 201, joined.text

    rating = await client.get(
        "/api/v2/ratings/leaderboard",
        params={"scope": "community", "community_id": community["id"]},
    )
    assert rating.status_code == 200, rating.text
    assert [item["user_id"] for item in rating.json()["items"]] == [
        alice["id"],
        bob["id"],
    ]

    missing = await client.get(
        "/api/v2/ratings/leaderboard",
        params={"scope": "community", "community_id": "00000000-0000-0000-0000-000000000000"},
    )
    assert missing.status_code == 404
    assert missing.json()["error_code"] == "COMMUNITY_NOT_FOUND"


@pytest.mark.parametrize("kind", ["COMMUNITY", "FEDERATION"])
async def test_community_rating_kinds_include_only_members(
    client: AsyncClient,
    kind: str,
) -> None:
    owner, owner_headers = await register_user(client)
    member, member_headers = await register_user(client)
    outsider, outsider_headers = await register_user(client)
    await _create_workout(client, owner_headers, 80)
    await _create_workout(client, member_headers, 50)
    await _create_workout(client, outsider_headers, 120)

    created = await client.post(
        "/api/v2/communities",
        headers=idempotent(owner_headers),
        json={"name": f"Клуб {kind}", "kind": kind},
    )
    assert created.status_code == 201, created.text
    community_id = created.json()["id"]
    joined = await client.post(
        f"/api/v2/communities/{community_id}/members",
        headers=member_headers,
    )
    assert joined.status_code == 201, joined.text

    rating = await client.get(
        "/api/v2/ratings/leaderboard",
        params={"scope": "community", "community_id": community_id},
    )
    assert rating.status_code == 200, rating.text
    items = rating.json()["items"]
    assert [item["user_id"] for item in items] == [owner["id"], member["id"]]
    assert [item["score"] for item in items] == [80, 50]
    assert str(outsider["id"]) not in {item["user_id"] for item in items}


async def test_inactive_users_and_zero_score_are_excluded(
    client: AsyncClient,
    isolated_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    active, active_headers = await register_user(client)
    inactive, inactive_headers = await register_user(client)
    zero, _ = await register_user(client)
    await _create_workout(client, active_headers, 60)
    await _create_workout(client, inactive_headers, 120)

    async with isolated_sessionmaker() as session:
        await session.execute(
            update(UserORM).where(UserORM.id == UUID(str(inactive["id"]))).values(is_active=False)
        )
        await session.commit()

    response = await client.get(
        "/api/v2/ratings/leaderboard",
        params={"scope": "global", "limit": 100},
    )
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert [(item["user_id"], item["score"], item["position"]) for item in items] == [
        (active["id"], 60, 1),
    ]
    assert str(inactive["id"]) not in {item["user_id"] for item in items}
    assert str(zero["id"]) not in {item["user_id"] for item in items}


async def test_my_rating_requires_auth_and_active_user(
    client: AsyncClient,
    isolated_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    anonymous = await client.get("/api/v2/ratings/me")
    assert anonymous.status_code == 401
    assert anonymous.json()["error_code"] == "NOT_AUTHENTICATED"

    user, headers = await register_user(client)
    async with isolated_sessionmaker() as session:
        await session.execute(
            update(UserORM).where(UserORM.id == UUID(str(user["id"]))).values(is_active=False)
        )
        await session.commit()

    inactive = await client.get("/api/v2/ratings/me", headers=headers)
    assert inactive.status_code == 403
    assert inactive.json()["error_code"] == "USER_INACTIVE"


async def test_my_rating_score_zero_returns_null_positions(client: AsyncClient) -> None:
    _, headers = await register_user(
        client,
        country="Россия",
        region="Московская область",
        city="Москва",
    )
    response = await client.get("/api/v2/ratings/me", headers=headers)
    assert response.status_code == 200, response.text
    assert response.json() == {
        "score": 0,
        "global_position": None,
        "city_position": None,
        "region_position": None,
        "republic_position": None,
    }


async def test_ties_are_ordered_by_user_id(
    client: AsyncClient,
) -> None:
    users: list[dict[str, object]] = []
    for _ in range(3):
        user, headers = await register_user(client)
        await _create_workout(client, headers, 30)
        users.append(user)

    expected_ids = [
        item["id"]
        for item in sorted(
            users,
            key=lambda user: UUID(str(user["id"])),
        )
    ]
    response = await client.get(
        "/api/v2/ratings/leaderboard",
        params={"scope": "global", "limit": 100},
    )
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert [item["user_id"] for item in items] == expected_ids
    assert [item["position"] for item in items] == [1, 2, 3]
    assert [item["score"] for item in items] == [30, 30, 30]


async def test_leaderboard_rejects_invalid_scope_and_location_params(
    client: AsyncClient,
) -> None:
    invalid_requests = [
        {"scope": "continent"},
        {},
        {"scope": "city"},
        {"scope": "city", "country": "Россия"},
        {"scope": "city", "city": "Москва"},
        {"scope": "region", "country": "Россия"},
        {"scope": "republic", "country": "Россия"},
        {"scope": "community"},
        {"scope": "global", "community_id": "00000000-0000-0000-0000-000000000000"},
        {
            "scope": "city",
            "country": "Россия",
            "city": "Москва",
            "community_id": "00000000-0000-0000-0000-000000000000",
        },
        {"scope": "region", "country": "Россия", "region": "Москва", "city": "Москва"},
        {"scope": "region", "country": "Россия", "region": "Москва", "republic": "Татарстан"},
        {"scope": "republic", "country": "Россия", "republic": "Татарстан", "region": "Москва"},
        {
            "scope": "republic",
            "country": "Россия",
            "republic": "Татарстан",
            "city": "Казань",
        },
        {
            "scope": "community",
            "community_id": "00000000-0000-0000-0000-000000000000",
            "city": "Москва",
        },
    ]
    for params in invalid_requests:
        response = await client.get("/api/v2/ratings/leaderboard", params=params)
        assert response.status_code == 422, (params, response.text)
        assert response.json()["error_code"] == "VALIDATION_ERROR"


async def test_my_rating_returns_null_positions_without_geography(
    client: AsyncClient,
) -> None:
    _, no_geo_headers = await register_user(client)
    await _create_workout(client, no_geo_headers, 60)

    _, region_only_headers = await register_user(
        client,
        country="Россия",
        region="Московская область",
    )
    await _create_workout(client, region_only_headers, 30)

    _, city_without_country_headers = await register_user(
        client,
        city="Москва",
    )
    await _create_workout(client, city_without_country_headers, 10)

    no_geo_rating = await client.get("/api/v2/ratings/me", headers=no_geo_headers)
    assert no_geo_rating.status_code == 200, no_geo_rating.text
    assert no_geo_rating.json() == {
        "score": 60,
        "global_position": 1,
        "city_position": None,
        "region_position": None,
        "republic_position": None,
    }

    region_rating = await client.get("/api/v2/ratings/me", headers=region_only_headers)
    assert region_rating.status_code == 200, region_rating.text
    assert region_rating.json() == {
        "score": 30,
        "global_position": 2,
        "city_position": None,
        "region_position": 1,
        "republic_position": None,
    }

    city_rating = await client.get(
        "/api/v2/ratings/me",
        headers=city_without_country_headers,
    )
    assert city_rating.status_code == 200, city_rating.text
    assert city_rating.json() == {
        "score": 10,
        "global_position": 3,
        "city_position": None,
        "region_position": None,
        "republic_position": None,
    }


async def test_rating_cursor_is_bound_to_location(
    client: AsyncClient,
) -> None:
    _, alice_headers = await register_user(
        client,
        country="Россия",
        region="Московская область",
        city="Москва",
    )
    _, bob_headers = await register_user(
        client,
        country="Россия",
        region="Московская область",
        city="Москва",
    )
    _, carol_headers = await register_user(
        client,
        country="Россия",
        region="Ленинградская область",
        city="Санкт-Петербург",
    )
    await _create_workout(client, alice_headers, 60)
    await _create_workout(client, bob_headers, 40)
    await _create_workout(client, carol_headers, 80)

    city_page = await client.get(
        "/api/v2/ratings/leaderboard",
        params={
            "scope": "city",
            "country": "Россия",
            "region": "Московская область",
            "city": "Москва",
            "limit": 1,
        },
    )
    assert city_page.status_code == 200, city_page.text
    city_cursor = city_page.json()["next_cursor"]
    assert city_cursor

    same_city = await client.get(
        "/api/v2/ratings/leaderboard",
        params={
            "scope": "city",
            "country": "Россия",
            "region": "Московская область",
            "city": "Москва",
            "limit": 1,
            "cursor": city_cursor,
        },
    )
    assert same_city.status_code == 200, same_city.text

    other_city = await client.get(
        "/api/v2/ratings/leaderboard",
        params={
            "scope": "city",
            "country": "Россия",
            "region": "Ленинградская область",
            "city": "Санкт-Петербург",
            "limit": 1,
            "cursor": city_cursor,
        },
    )
    assert other_city.status_code == 400
    assert other_city.json()["error_code"] == "INVALID_CURSOR"

    without_region = await client.get(
        "/api/v2/ratings/leaderboard",
        params={
            "scope": "city",
            "country": "Россия",
            "city": "Москва",
            "limit": 1,
            "cursor": city_cursor,
        },
    )
    assert without_region.status_code == 400
    assert without_region.json()["error_code"] == "INVALID_CURSOR"

    region_page = await client.get(
        "/api/v2/ratings/leaderboard",
        params={
            "scope": "region",
            "country": "Россия",
            "region": "Московская область",
            "limit": 1,
        },
    )
    assert region_page.status_code == 200, region_page.text
    region_cursor = region_page.json()["next_cursor"]
    assert region_cursor

    other_region = await client.get(
        "/api/v2/ratings/leaderboard",
        params={
            "scope": "region",
            "country": "Россия",
            "region": "Ленинградская область",
            "limit": 1,
            "cursor": region_cursor,
        },
    )
    assert other_region.status_code == 400
    assert other_region.json()["error_code"] == "INVALID_CURSOR"


async def test_leaderboard_pagination_is_complete_without_duplicates(
    client: AsyncClient,
) -> None:
    scores = [50, 40, 30, 30, 20]
    users: list[dict[str, object]] = []
    for score in scores:
        user, headers = await register_user(
            client,
            country="Россия",
            region="Московская область",
            city="Москва",
        )
        await _create_workout(client, headers, score)
        users.append(user)

    score_by_id = {str(user["id"]): score for user, score in zip(users, scores, strict=True)}
    expected_order = sorted(
        score_by_id,
        key=lambda user_id: (-score_by_id[user_id], UUID(user_id)),
    )

    seen: list[tuple[str, int]] = []
    cursor: str | None = None
    while True:
        params: dict[str, object] = {
            "scope": "city",
            "country": "Россия",
            "region": "Московская область",
            "city": "Москва",
            "limit": 2,
        }
        if cursor is not None:
            params["cursor"] = cursor
        response = await client.get("/api/v2/ratings/leaderboard", params=params)
        assert response.status_code == 200, response.text
        body = response.json()
        seen.extend((item["user_id"], item["position"]) for item in body["items"])
        if not body["has_more"]:
            assert body["next_cursor"] is None
            break
        assert body["next_cursor"]
        cursor = body["next_cursor"]

    assert [user_id for user_id, _ in seen] == expected_order
    assert [position for _, position in seen] == [1, 2, 3, 4, 5]
    assert len({user_id for user_id, _ in seen}) == len(scores)


async def test_geography_filters_are_trimmed_and_case_normalized(client: AsyncClient) -> None:
    user, headers = await register_user(
        client,
        country="  РоссИЯ  ",
        region="Московская    область",
        city="Москва",
    )
    await _create_workout(client, headers, 45)

    city = await client.get(
        "/api/v2/ratings/leaderboard",
        params={
            "scope": "city",
            "country": "  россия  ",
            "region": " московская   ОБЛАСТЬ ",
            "city": "   МОСКВА  ",
        },
    )
    assert city.status_code == 200, city.text
    assert [item["user_id"] for item in city.json()["items"]] == [user["id"]]

    region = await client.get(
        "/api/v2/ratings/leaderboard",
        params={
            "scope": "region",
            "country": " РОССИЯ ",
            "region": "  московская    область  ",
        },
    )
    assert region.status_code == 200, region.text
    assert [item["user_id"] for item in region.json()["items"]] == [user["id"]]

    me = await client.get("/api/v2/ratings/me", headers=headers)
    assert me.status_code == 200, me.text
    assert me.json() == {
        "score": 45,
        "global_position": 1,
        "city_position": 1,
        "region_position": 1,
        "republic_position": None,
    }


async def test_profile_geography_change_updates_my_rating(client: AsyncClient) -> None:
    _, alice_headers = await register_user(
        client,
        country="Россия",
        region="Московская область",
        city="Москва",
    )
    _, bob_headers = await register_user(
        client,
        country="Россия",
        region="Московская область",
        city="Москва",
    )
    await _create_workout(client, alice_headers, 60)
    await _create_workout(client, bob_headers, 100)

    before = await client.get("/api/v2/ratings/me", headers=alice_headers)
    assert before.status_code == 200, before.text
    assert before.json() == {
        "score": 60,
        "global_position": 2,
        "city_position": 2,
        "region_position": 2,
        "republic_position": None,
    }

    updated = await client.patch(
        "/api/v2/user/profile",
        headers=alice_headers,
        json={
            "country": "Россия",
            "region": "Республика Татарстан",
            "city": "Казань",
        },
    )
    assert updated.status_code == 200, updated.text

    moved = await client.get("/api/v2/ratings/me", headers=alice_headers)
    assert moved.status_code == 200, moved.text
    assert moved.json() == {
        "score": 60,
        "global_position": 2,
        "city_position": 1,
        "region_position": 1,
        "republic_position": None,
    }


async def test_calories_do_not_affect_rating_score(client: AsyncClient) -> None:
    user, headers = await register_user(
        client,
        country="Россия",
        region="Московская область",
        city="Москва",
    )
    workout = await _create_workout(client, headers, 45, calories=9999)
    assert workout["calories"] == 9999

    leaderboard = await client.get(
        "/api/v2/ratings/leaderboard",
        params={"scope": "global", "limit": 100},
    )
    assert leaderboard.status_code == 200, leaderboard.text
    assert [
        (item["user_id"], item["score"], item["position"]) for item in leaderboard.json()["items"]
    ] == [(user["id"], 45, 1)]

    me = await client.get("/api/v2/ratings/me", headers=headers)
    assert me.status_code == 200, me.text
    assert me.json()["score"] == 45


async def test_rating_use_cases_log_without_geography_or_pii(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    alice, alice_headers = await register_user(
        client,
        country="Россия",
        region="Московская область",
        city="Москва",
    )
    bob, bob_headers = await register_user(
        client,
        country="Россия",
        region="Московская область",
        city="Москва",
    )
    await _create_workout(client, alice_headers, 60)
    await _create_workout(client, bob_headers, 40)

    recorder = RecordingLogger()
    monkeypatch.setattr(dependencies_module, "logger", recorder)
    monkeypatch.setattr(rating_repository_module, "logger", recorder)

    leaderboard = await client.get(
        "/api/v2/ratings/leaderboard",
        params={
            "scope": "city",
            "country": "Россия",
            "region": "Московская область",
            "city": "Москва",
        },
    )
    assert leaderboard.status_code == 200, leaderboard.text
    me = await client.get("/api/v2/ratings/me", headers=alice_headers)
    assert me.status_code == 200, me.text

    events = [event for event, _ in recorder.entries]
    for prefix in ("list_leaderboard", "get_my_rating"):
        entering = f"{prefix}.entering"
        completed = f"{prefix}.completed"
        assert entering in events
        assert completed in events
        assert events.index(entering) < events.index(completed)
    for repository_event in (
        "rating_repository.leaderboard.entering",
        "rating_repository.leaderboard.completed",
        "rating_repository.get_score.entering",
        "rating_repository.get_score.completed",
        "rating_repository.get_position.entering",
        "rating_repository.get_position.completed",
    ):
        assert repository_event in events

    allowed_keys = {"scope", "limit", "result_count", "has_more"}
    forbidden_keys = {
        "country",
        "region",
        "republic",
        "city",
        "username",
        "score",
        "user_id",
        "community_id",
        "latitude",
        "longitude",
    }
    for _, fields in recorder.entries:
        assert set(fields).issubset(allowed_keys), fields
        assert forbidden_keys.isdisjoint(fields)

    serialized = repr(recorder.entries)
    for forbidden_value in (
        "Россия",
        "Московская область",
        "Москва",
        str(alice["username"]),
        str(alice["id"]),
        str(bob["username"]),
        str(bob["id"]),
    ):
        assert forbidden_value not in serialized
