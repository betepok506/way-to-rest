# Рейтинги: пользователи, города, регионы, республики и сообщества.

from datetime import timedelta

from httpx import AsyncClient

from app.core.time import now_utc
from tests.integration.helpers import idempotent, iso, register_user


async def _create_workout(
    client: AsyncClient,
    headers: dict[str, str],
    minutes: int,
) -> dict[str, object]:
    response = await client.post(
        "/api/v2/workouts",
        headers=idempotent(headers),
        json={
            "kind": "RUNNING",
            "started_at": iso(now_utc() - timedelta(hours=1)),
            "duration_minutes": minutes,
            "distance_km": 5.0,
        },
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
