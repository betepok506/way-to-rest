# Тренировки: бег, зал, ownership, PATCH и валидация.

from datetime import timedelta

from httpx import AsyncClient

from app.core.time import now_utc
from tests.integration.helpers import idempotent, iso, register_user


async def _create_running(client: AsyncClient, headers: dict[str, str], **overrides):
    now = now_utc()
    payload: dict[str, object] = {
        "kind": "RUNNING",
        "started_at": iso(now - timedelta(hours=1)),
        "duration_minutes": 30,
        "calories": 320,
        "distance_km": 5.0,
        "details": {"heart_rate_avg": 150, "elevation_gain_m": 20.0, "rpe": 6},
        "notes": "Утренний бег",
    }
    payload.update(overrides)
    response = await client.post(
        "/api/v2/workouts",
        headers=idempotent(headers),
        json=payload,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _create_gym(client: AsyncClient, headers: dict[str, str], **overrides):
    now = now_utc()
    payload: dict[str, object] = {
        "kind": "GYM",
        "started_at": iso(now - timedelta(hours=2)),
        "duration_minutes": 60,
        "calories": 400,
        "details": {
            "rpe": 7,
            "exercises": [
                {
                    "name": "Жим лёжа",
                    "sets": [
                        {"reps": 10, "weight_kg": 60},
                        {"reps": 8, "weight_kg": 65},
                    ],
                }
            ],
        },
        "notes": "Силовая",
    }
    payload.update(overrides)
    response = await client.post(
        "/api/v2/workouts",
        headers=idempotent(headers),
        json=payload,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_workout_create_list_get_update_delete(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
) -> None:
    running = await _create_running(client, auth_headers)
    gym = await _create_gym(client, auth_headers)
    assert running["user_id"] == registered_user["id"]
    assert running["total_volume_kg"] is None
    assert gym["total_volume_kg"] == 1120.0
    assert gym["distance_km"] is None

    listed = await client.get("/api/v2/workouts", headers=auth_headers)
    assert listed.status_code == 200, listed.text
    assert [item["id"] for item in listed.json()["items"]] == [running["id"], gym["id"]]

    filtered = await client.get(
        "/api/v2/workouts",
        headers=auth_headers,
        params={"kind": "GYM"},
    )
    assert filtered.status_code == 200, filtered.text
    assert [item["id"] for item in filtered.json()["items"]] == [gym["id"]]

    first_page = await client.get(
        "/api/v2/workouts",
        headers=auth_headers,
        params={"limit": 1},
    )
    assert first_page.status_code == 200, first_page.text
    assert first_page.json()["has_more"] is True
    second_page = await client.get(
        "/api/v2/workouts",
        headers=auth_headers,
        params={"limit": 1, "cursor": first_page.json()["next_cursor"]},
    )
    assert second_page.status_code == 200, second_page.text
    assert second_page.json()["items"][0]["id"] != first_page.json()["items"][0]["id"]

    changed_filter = await client.get(
        "/api/v2/workouts",
        headers=auth_headers,
        params={
            "limit": 1,
            "kind": "GYM",
            "cursor": first_page.json()["next_cursor"],
        },
    )
    assert changed_filter.status_code == 400
    assert changed_filter.json()["error_code"] == "INVALID_CURSOR"

    updated = await client.patch(
        f"/api/v2/workouts/{running['id']}",
        headers=auth_headers,
        json={
            "kind": "RUNNING",
            "duration_minutes": 40,
            "notes": None,
            "details": {"rpe": 8},
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["duration_minutes"] == 40
    assert updated.json()["notes"] is None
    assert updated.json()["details"] == {"rpe": 8}

    gym_updated = await client.patch(
        f"/api/v2/workouts/{gym['id']}",
        headers=auth_headers,
        json={
            "kind": "GYM",
            "details": {"exercises": [{"name": "Присед", "sets": [{"reps": 5, "weight_kg": 100}]}]},
        },
    )
    assert gym_updated.status_code == 200, gym_updated.text
    assert gym_updated.json()["total_volume_kg"] == 500.0
    assert gym_updated.json()["details"] == {
        "exercises": [{"name": "Присед", "sets": [{"reps": 5, "weight_kg": 100.0}]}]
    }

    fetched = await client.get(f"/api/v2/workouts/{running['id']}", headers=auth_headers)
    assert fetched.status_code == 200
    deleted = await client.delete(
        f"/api/v2/workouts/{running['id']}",
        headers=auth_headers,
    )
    assert deleted.status_code == 200
    missing = await client.get(
        f"/api/v2/workouts/{running['id']}",
        headers=auth_headers,
    )
    assert missing.status_code == 404
    assert missing.json()["error_code"] == "WORKOUT_NOT_FOUND"


async def test_workout_validation_and_ownership(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    future = await client.post(
        "/api/v2/workouts",
        headers=idempotent(auth_headers),
        json={
            "kind": "RUNNING",
            "started_at": iso(now_utc() + timedelta(hours=1)),
            "duration_minutes": 30,
            "distance_km": 5.0,
        },
    )
    assert future.status_code == 422
    assert future.json()["error_code"] == "VALIDATION_ERROR"

    wrong_fields = await client.post(
        "/api/v2/workouts",
        headers=idempotent(auth_headers),
        json={
            "kind": "RUNNING",
            "started_at": iso(now_utc() - timedelta(hours=1)),
            "duration_minutes": 30,
            "distance_km": 5.0,
            "details": {"exercises": [{"name": "Присед", "sets": [{"reps": 5, "weight_kg": 100}]}]},
        },
    )
    assert wrong_fields.status_code == 422

    running_infinite = await client.post(
        "/api/v2/workouts",
        headers={
            **idempotent(auth_headers),
            "Content-Type": "application/json",
        },
        content=(
            "{"
            '"kind":"RUNNING",'
            f'"started_at":"{iso(now_utc() - timedelta(hours=1))}",'
            '"duration_minutes":30,'
            '"distance_km":1e309'
            "}"
        ),
    )
    assert running_infinite.status_code == 422

    gym_infinite = await client.post(
        "/api/v2/workouts",
        headers={
            **idempotent(auth_headers),
            "Content-Type": "application/json",
        },
        content=(
            "{"
            '"kind":"GYM",'
            f'"started_at":"{iso(now_utc() - timedelta(hours=1))}",'
            '"duration_minutes":30,'
            '"details":{"exercises":[{"name":"Присед",'
            '"sets":[{"reps":5,"weight_kg":1e309}]}]}'
            "}"
        ),
    )
    assert gym_infinite.status_code == 422

    gym_nul = await client.post(
        "/api/v2/workouts",
        headers=idempotent(auth_headers),
        json={
            "kind": "GYM",
            "started_at": iso(now_utc() - timedelta(hours=1)),
            "duration_minutes": 30,
            "details": {
                "exercises": [
                    {
                        "name": "bad\u0000name",
                        "sets": [{"reps": 5, "weight_kg": 100}],
                    }
                ]
            },
        },
    )
    assert gym_nul.status_code == 201, gym_nul.text
    assert gym_nul.json()["details"]["exercises"][0]["name"] == "badname"

    gym_nul_only = await client.post(
        "/api/v2/workouts",
        headers=idempotent(auth_headers),
        json={
            "kind": "GYM",
            "started_at": iso(now_utc() - timedelta(hours=1)),
            "duration_minutes": 30,
            "details": {
                "exercises": [
                    {
                        "name": "\u0000",
                        "sets": [{"reps": 5, "weight_kg": 100}],
                    }
                ]
            },
        },
    )
    assert gym_nul_only.status_code == 422

    running = await _create_running(client, auth_headers)
    bad_update = await client.patch(
        f"/api/v2/workouts/{running['id']}",
        headers=auth_headers,
        json={"kind": "GYM", "details": {"exercises": []}},
    )
    assert bad_update.status_code == 422

    other, other_headers = await register_user(client)
    not_found = await client.get(
        f"/api/v2/workouts/{running['id']}",
        headers=other_headers,
    )
    assert not_found.status_code == 404
    assert not_found.json()["error_code"] == "WORKOUT_NOT_FOUND"
