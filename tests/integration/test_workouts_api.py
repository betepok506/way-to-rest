# Тренировки: бег, зал, ownership, PATCH и валидация.

from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import app.infrastructure.persistence.repositories.workout_repository as workout_repository_module
import app.presentation.api.dependencies as dependencies_module
from app.core.time import now_utc
from app.infrastructure.persistence.models import WorkoutORM
from tests.factories import WorkoutPayloadFactory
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


async def _create_running(client: AsyncClient, headers: dict[str, str], **overrides):
    now = now_utc()
    payload: dict[str, object] = WorkoutPayloadFactory.build(
        kind="RUNNING",
        started_at=iso(now - timedelta(hours=1)),
    )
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
    payload: dict[str, object] = WorkoutPayloadFactory.build(
        kind="GYM",
        started_at=iso(now - timedelta(hours=2)),
        duration_minutes=60,
        calories=400,
        details={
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
    )
    payload.pop("distance_km", None)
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


async def test_workout_list_date_filters_and_kind_combination(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    now = now_utc()
    old_running = await _create_running(
        client,
        auth_headers,
        started_at=iso(now - timedelta(days=5)),
    )
    middle_gym = await _create_gym(
        client,
        auth_headers,
        started_at=iso(now - timedelta(days=3)),
    )
    recent_running = await _create_running(
        client,
        auth_headers,
        started_at=iso(now - timedelta(days=1)),
    )

    async def _list_ids(**params: object) -> list[str]:
        response = await client.get(
            "/api/v2/workouts",
            headers=auth_headers,
            params=params,
        )
        assert response.status_code == 200, response.text
        return [item["id"] for item in response.json()["items"]]

    assert await _list_ids(
        started_from=iso(now - timedelta(days=4)),
        started_to=iso(now - timedelta(days=2)),
    ) == [middle_gym["id"]]
    assert await _list_ids(started_from=iso(now - timedelta(days=2))) == [recent_running["id"]]
    assert await _list_ids(started_to=iso(now - timedelta(days=4))) == [old_running["id"]]
    assert await _list_ids(
        kind="RUNNING",
        started_from=iso(now - timedelta(days=4)),
    ) == [recent_running["id"]]
    assert await _list_ids(
        kind="GYM",
        started_from=iso(now - timedelta(days=4)),
        started_to=iso(now - timedelta(days=2)),
    ) == [middle_gym["id"]]

    invalid_range = await client.get(
        "/api/v2/workouts",
        headers=auth_headers,
        params={
            "started_from": iso(now - timedelta(days=1)),
            "started_to": iso(now - timedelta(days=3)),
        },
    )
    assert invalid_range.status_code == 422
    assert invalid_range.json()["error_code"] == "VALIDATION_ERROR"


async def test_workout_kind_specific_payload_rules(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    now = now_utc()
    base: dict[str, object] = {
        "started_at": iso(now - timedelta(hours=1)),
        "duration_minutes": 30,
    }
    running_details: dict[str, object] = {"rpe": 5}
    gym_details: dict[str, object] = {
        "exercises": [
            {
                "name": "Присед",
                "sets": [{"reps": 5, "weight_kg": 100}],
            }
        ]
    }

    missing_distance = await client.post(
        "/api/v2/workouts",
        headers=idempotent(auth_headers),
        json={**base, "kind": "RUNNING", "details": running_details},
    )
    assert missing_distance.status_code == 422

    running_with_gym_details = await client.post(
        "/api/v2/workouts",
        headers=idempotent(auth_headers),
        json={**base, "kind": "RUNNING", "distance_km": 5.0, "details": gym_details},
    )
    assert running_with_gym_details.status_code == 422

    gym_with_distance = await client.post(
        "/api/v2/workouts",
        headers=idempotent(auth_headers),
        json={**base, "kind": "GYM", "distance_km": 5.0, "details": gym_details},
    )
    assert gym_with_distance.status_code == 422

    empty_exercises = await client.post(
        "/api/v2/workouts",
        headers=idempotent(auth_headers),
        json={**base, "kind": "GYM", "details": {"exercises": []}},
    )
    assert empty_exercises.status_code == 422

    empty_sets = await client.post(
        "/api/v2/workouts",
        headers=idempotent(auth_headers),
        json={
            **base,
            "kind": "GYM",
            "details": {"exercises": [{"name": "Присед", "sets": []}]},
        },
    )
    assert empty_sets.status_code == 422

    running = await _create_running(client, auth_headers)
    assert running["distance_km"] == 5.0
    assert running["total_volume_kg"] is None


async def test_workout_rejects_zero_and_negative_values(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    base: dict[str, object] = {
        "kind": "RUNNING",
        "started_at": iso(now_utc() - timedelta(hours=1)),
        "duration_minutes": 30,
        "distance_km": 5.0,
    }
    invalid_running = [
        {**base, "duration_minutes": 0},
        {**base, "duration_minutes": -1},
        {**base, "calories": -1},
        {**base, "distance_km": 0},
        {**base, "distance_km": -0.5},
        {**base, "details": {"heart_rate_avg": 29}},
        {**base, "details": {"heart_rate_avg": 251}},
        {**base, "details": {"elevation_gain_m": -1}},
        {**base, "details": {"rpe": 0}},
        {**base, "details": {"rpe": 11}},
        {**base, "notes": "x" * 2001},
    ]
    for payload in invalid_running:
        response = await client.post(
            "/api/v2/workouts",
            headers=idempotent(auth_headers),
            json=payload,
        )
        assert response.status_code == 422, payload
        assert response.json()["error_code"] == "VALIDATION_ERROR"

    gym_base: dict[str, object] = {
        "kind": "GYM",
        "started_at": iso(now_utc() - timedelta(hours=1)),
        "duration_minutes": 30,
        "details": {
            "exercises": [{"name": "Присед", "sets": [{"reps": 5, "weight_kg": 100}]}],
        },
    }
    invalid_sets: list[dict[str, object]] = [
        {"reps": 0, "weight_kg": 100},
        {"reps": -1, "weight_kg": 100},
        {"reps": 5, "weight_kg": -1},
    ]
    for set_item in invalid_sets:
        payload = {
            **gym_base,
            "details": {"exercises": [{"name": "Присед", "sets": [set_item]}]},
        }
        response = await client.post(
            "/api/v2/workouts",
            headers=idempotent(auth_headers),
            json=payload,
        )
        assert response.status_code == 422, payload
        assert response.json()["error_code"] == "VALIDATION_ERROR"


async def test_workout_accepts_boundary_values(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    started_at = iso(now_utc() - timedelta(hours=1))
    running = await client.post(
        "/api/v2/workouts",
        headers=idempotent(auth_headers),
        json={
            "kind": "RUNNING",
            "started_at": started_at,
            "duration_minutes": 1,
            "calories": 0,
            "distance_km": 0.1,
            "details": {
                "heart_rate_avg": 30,
                "elevation_gain_m": 0,
                "rpe": 1,
            },
        },
    )
    assert running.status_code == 201, running.text
    assert running.json()["duration_minutes"] == 1
    assert running.json()["calories"] == 0
    assert running.json()["distance_km"] == 0.1
    assert running.json()["details"] == {
        "heart_rate_avg": 30,
        "elevation_gain_m": 0.0,
        "rpe": 1,
    }

    gym = await client.post(
        "/api/v2/workouts",
        headers=idempotent(auth_headers),
        json={
            "kind": "GYM",
            "started_at": started_at,
            "duration_minutes": 1,
            "calories": 0,
            "details": {
                "rpe": 10,
                "exercises": [
                    {
                        "name": "Присед",
                        "sets": [{"reps": 1, "weight_kg": 0}],
                    }
                ],
            },
        },
    )
    assert gym.status_code == 201, gym.text
    assert gym.json()["total_volume_kg"] == 0.0
    assert gym.json()["distance_km"] is None


async def test_workout_patch_reaches_use_case_for_kind_change(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    running = await _create_running(client, auth_headers)
    valid_gym_details = {
        "rpe": 7,
        "exercises": [
            {
                "name": "Присед",
                "sets": [{"reps": 5, "weight_kg": 100}],
            }
        ],
    }
    kind_change = await client.patch(
        f"/api/v2/workouts/{running['id']}",
        headers=auth_headers,
        json={"kind": "GYM", "details": valid_gym_details},
    )
    assert kind_change.status_code == 422
    body = kind_change.json()
    assert body["error_code"] == "VALIDATION_ERROR"
    assert any(error["loc"][-1] == "kind" for error in body["details"]["errors"])

    still_running = await client.get(
        f"/api/v2/workouts/{running['id']}",
        headers=auth_headers,
    )
    assert still_running.status_code == 200
    assert still_running.json()["kind"] == "RUNNING"

    wrong_kind_details = await client.patch(
        f"/api/v2/workouts/{running['id']}",
        headers=auth_headers,
        json={"kind": "RUNNING", "details": valid_gym_details},
    )
    assert wrong_kind_details.status_code == 422

    gym = await _create_gym(client, auth_headers)
    gym_with_distance = await client.patch(
        f"/api/v2/workouts/{gym['id']}",
        headers=auth_headers,
        json={"kind": "GYM", "distance_km": 5.0},
    )
    assert gym_with_distance.status_code == 422

    gym_cleared_distance = await client.patch(
        f"/api/v2/workouts/{gym['id']}",
        headers=auth_headers,
        json={"kind": "GYM", "details": {"exercises": [{"name": "Присед", "sets": []}]}},
    )
    assert gym_cleared_distance.status_code == 422


async def test_workout_patch_rejects_future_started_at(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    running = await _create_running(client, auth_headers)
    future = await client.patch(
        f"/api/v2/workouts/{running['id']}",
        headers=auth_headers,
        json={
            "kind": "RUNNING",
            "started_at": iso(now_utc() + timedelta(hours=1)),
        },
    )
    assert future.status_code == 422
    body = future.json()
    assert body["error_code"] == "VALIDATION_ERROR"
    assert any(error["loc"][-1] == "started_at" for error in body["details"]["errors"])

    unchanged = await client.get(
        f"/api/v2/workouts/{running['id']}",
        headers=auth_headers,
    )
    assert unchanged.status_code == 200, unchanged.text
    assert unchanged.json()["started_at"] == running["started_at"]


async def test_workout_create_requires_idempotency_key(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    payload = WorkoutPayloadFactory.build(
        kind="RUNNING",
        started_at=iso(now_utc() - timedelta(hours=1)),
    )
    response = await client.post("/api/v2/workouts", headers=auth_headers, json=payload)
    assert response.status_code == 400
    assert response.json()["error_code"] == "IDEMPOTENCY_KEY_REQUIRED"

    listed = await client.get("/api/v2/workouts", headers=auth_headers)
    assert listed.status_code == 200, listed.text
    assert listed.json()["items"] == []


async def test_workout_patch_clears_nullable_fields_but_not_running_distance(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    running = await _create_running(
        client,
        auth_headers,
        calories=250,
        notes="Заметка о забеге",
    )

    cleared = await client.patch(
        f"/api/v2/workouts/{running['id']}",
        headers=auth_headers,
        json={"kind": "RUNNING", "calories": None, "notes": None},
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["calories"] is None
    assert cleared.json()["notes"] is None
    assert cleared.json()["distance_km"] == running["distance_km"]

    cleared_distance = await client.patch(
        f"/api/v2/workouts/{running['id']}",
        headers=auth_headers,
        json={"kind": "RUNNING", "distance_km": None},
    )
    assert cleared_distance.status_code == 422
    body = cleared_distance.json()
    assert body["error_code"] == "VALIDATION_ERROR"
    assert any("distance_km" in error["msg"] for error in body["details"]["errors"])

    unchanged = await client.get(
        f"/api/v2/workouts/{running['id']}",
        headers=auth_headers,
    )
    assert unchanged.status_code == 200, unchanged.text
    assert unchanged.json()["distance_km"] == running["distance_km"]


async def test_workout_use_case_logs_without_sensitive_fields(
    client: AsyncClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorder = RecordingLogger()
    monkeypatch.setattr(dependencies_module, "logger", recorder)
    monkeypatch.setattr(workout_repository_module, "logger", recorder)

    secret_notes = f"Секретные заметки {uuid4().hex}"
    payload = WorkoutPayloadFactory.build(
        kind="RUNNING",
        started_at=iso(now_utc() - timedelta(hours=1)),
        duration_minutes=37,
        calories=777,
        distance_km=5.5,
        notes=secret_notes,
        details={"heart_rate_avg": 123, "elevation_gain_m": 45.5, "rpe": 8},
    )
    created = await client.post(
        "/api/v2/workouts",
        headers=idempotent(auth_headers),
        json=payload,
    )
    assert created.status_code == 201, created.text
    workout_id = created.json()["id"]
    fetched = await client.get(f"/api/v2/workouts/{workout_id}", headers=auth_headers)
    assert fetched.status_code == 200, fetched.text
    listed = await client.get("/api/v2/workouts", headers=auth_headers)
    assert listed.status_code == 200, listed.text
    updated = await client.patch(
        f"/api/v2/workouts/{workout_id}",
        headers=auth_headers,
        json={
            "kind": "RUNNING",
            "duration_minutes": 41,
            "calories": None,
            "notes": None,
            "details": {"rpe": 9, "heart_rate_avg": 150},
        },
    )
    assert updated.status_code == 200, updated.text
    deleted = await client.delete(f"/api/v2/workouts/{workout_id}", headers=auth_headers)
    assert deleted.status_code == 200, deleted.text

    events = [event for event, _ in recorder.entries]
    for prefix in (
        "create_workout",
        "get_workout",
        "list_workouts",
        "update_workout",
        "delete_workout",
    ):
        entering = f"{prefix}.entering"
        completed = f"{prefix}.completed"
        assert entering in events
        assert completed in events
        assert events.index(entering) < events.index(completed)

    allowed_keys = {
        "user_id",
        "workout_id",
        "kind",
        "started_at",
        "limit",
        "result_count",
        "has_more",
        "changed_count",
        "found",
        "deleted",
    }
    forbidden_keys = {
        "notes",
        "details",
        "heart_rate_avg",
        "elevation_gain_m",
        "rpe",
        "calories",
        "weight_kg",
        "reps",
        "exercises",
        "distance_km",
        "latitude",
        "longitude",
    }
    for _, fields in recorder.entries:
        assert set(fields).issubset(allowed_keys), fields
        assert forbidden_keys.isdisjoint(fields)

    serialized = repr(recorder.entries)
    assert secret_notes not in serialized
    for forbidden in (
        "notes",
        "details",
        "heart_rate_avg",
        "elevation_gain_m",
        "rpe",
        "calories",
        "weight_kg",
        "reps",
        "exercises",
        "distance_km",
    ):
        assert forbidden not in serialized


async def test_workout_foreign_patch_and_delete_are_not_found(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    running = await _create_running(client, auth_headers)
    _, other_headers = await register_user(client)

    patch = await client.patch(
        f"/api/v2/workouts/{running['id']}",
        headers=other_headers,
        json={"kind": "RUNNING", "duration_minutes": 45},
    )
    assert patch.status_code == 404
    assert patch.json()["error_code"] == "WORKOUT_NOT_FOUND"

    delete = await client.delete(
        f"/api/v2/workouts/{running['id']}",
        headers=other_headers,
    )
    assert delete.status_code == 404
    assert delete.json()["error_code"] == "WORKOUT_NOT_FOUND"

    still_there = await client.get(
        f"/api/v2/workouts/{running['id']}",
        headers=auth_headers,
    )
    assert still_there.status_code == 200
    assert still_there.json()["duration_minutes"] == 30


async def test_workout_create_retry_with_same_idempotency_key(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    headers = idempotent(auth_headers)
    payload = WorkoutPayloadFactory.build(
        kind="RUNNING",
        started_at=iso(now_utc() - timedelta(hours=1)),
    )
    first = await client.post("/api/v2/workouts", headers=headers, json=payload)
    assert first.status_code == 201, first.text
    second = await client.post("/api/v2/workouts", headers=headers, json=payload)
    assert second.status_code == 201, second.text
    assert second.json()["id"] == first.json()["id"]

    listed = await client.get("/api/v2/workouts", headers=auth_headers)
    assert listed.status_code == 200, listed.text
    assert [item["id"] for item in listed.json()["items"]] == [first.json()["id"]]


async def test_workout_db_constraints_reject_invalid_rows(
    isolated_sessionmaker: async_sessionmaker[AsyncSession],
    registered_user: dict[str, object],
) -> None:
    user_id = UUID(str(registered_user["id"]))
    invalid_rows: list[dict[str, object]] = [
        {
            "kind": "RUNNING",
            "duration_minutes": 0,
            "distance_km": 5.0,
            "total_volume_kg": None,
            "details": {},
        },
        {
            "kind": "RUNNING",
            "duration_minutes": 30,
            "distance_km": None,
            "total_volume_kg": None,
            "details": {},
        },
        {
            "kind": "RUNNING",
            "duration_minutes": 30,
            "distance_km": 5.0,
            "total_volume_kg": 1.0,
            "details": {},
        },
        {
            "kind": "GYM",
            "duration_minutes": 30,
            "distance_km": 5.0,
            "total_volume_kg": 0.0,
            "details": {"exercises": []},
        },
        {
            "kind": "GYM",
            "duration_minutes": 30,
            "distance_km": None,
            "total_volume_kg": None,
            "details": {"exercises": []},
        },
        {
            "kind": "YOGA",
            "duration_minutes": 30,
            "distance_km": None,
            "total_volume_kg": None,
            "details": {},
        },
    ]
    for row in invalid_rows:
        async with isolated_sessionmaker() as session:
            session.add(
                WorkoutORM(
                    id=uuid4(),
                    user_id=user_id,
                    kind=str(row["kind"]),
                    started_at=now_utc() - timedelta(hours=1),
                    duration_minutes=int(row["duration_minutes"]),  # type: ignore[arg-type]
                    calories=None,
                    distance_km=row["distance_km"],  # type: ignore[arg-type]
                    total_volume_kg=row["total_volume_kg"],  # type: ignore[arg-type]
                    details=row["details"],
                    notes=None,
                )
            )
            with pytest.raises(IntegrityError):
                await session.flush()
            await session.rollback()


async def test_workout_summary_requires_auth_and_starts_empty(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    unauthorized = await client.get("/api/v2/workouts/summary")
    assert unauthorized.status_code == 401
    assert unauthorized.json()["error_code"] == "NOT_AUTHENTICATED"

    response = await client.get("/api/v2/workouts/summary", headers=auth_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["totals"] == {
        "workouts_count": 0,
        "duration_minutes": 0,
        "distance_km": 0.0,
        "calories": 0,
    }
    assert body["kinds"] == []
    assert len(body["monthly"]) == 6
    assert all(item["workouts_count"] == 0 for item in body["monthly"])
    months = [item["month"] for item in body["monthly"]]
    assert months == sorted(months)
    assert months[-1] == now_utc().strftime("%Y-%m")


async def test_workout_summary_aggregates_only_own_workouts(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    now = now_utc()
    await _create_running(
        client,
        auth_headers,
        started_at=iso(now - timedelta(hours=1)),
        duration_minutes=30,
        calories=350,
        distance_km=5.0,
    )
    await _create_running(
        client,
        auth_headers,
        started_at=iso(now - timedelta(days=10)),
        duration_minutes=45,
        calories=450,
        distance_km=7.5,
    )
    await _create_gym(
        client,
        auth_headers,
        started_at=iso(now - timedelta(days=20)),
    )
    _, other_headers = await register_user(client)
    await _create_running(
        client,
        other_headers,
        started_at=iso(now - timedelta(hours=2)),
        duration_minutes=99,
        calories=999,
        distance_km=21.0,
    )

    response = await client.get("/api/v2/workouts/summary", headers=auth_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["totals"] == {
        "workouts_count": 3,
        "duration_minutes": 135,
        "distance_km": 12.5,
        "calories": 1200,
    }
    assert body["kinds"] == [
        {
            "kind": "RUNNING",
            "workouts_count": 2,
            "duration_minutes": 75,
            "distance_km": 12.5,
            "calories": 800,
        },
        {
            "kind": "GYM",
            "workouts_count": 1,
            "duration_minutes": 60,
            "distance_km": 0.0,
            "calories": 400,
        },
    ]
    monthly = body["monthly"]
    assert len(monthly) == 6
    assert [item["month"] for item in monthly] == sorted(item["month"] for item in monthly)
    assert monthly[-1]["month"] == now.strftime("%Y-%m")
    assert sum(item["workouts_count"] for item in monthly) == 3
    assert sum(item["duration_minutes"] for item in monthly) == 135
    assert sum(item["distance_km"] for item in monthly) == pytest.approx(12.5)
    assert sum(item["calories"] for item in monthly) == 1200
