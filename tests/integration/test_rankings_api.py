# FEAT-015: расчёт рейтинга, таблица лидеров, история, достижения и профиль.

from datetime import datetime, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

import app.presentation.api.dependencies as dependencies_module
from app.core.time import now_utc
from app.infrastructure.persistence.models import UserORM
from tests.factories import WorkoutPayloadFactory
from tests.integration.helpers import idempotent, iso, register_user, update_profile


class RecordingLogger:
    def __init__(self) -> None:
        self.entries: list[tuple[str, dict[str, object]]] = []

    def info(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def warning(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def error(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))


async def _create_running(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    started_at: datetime,
    distance_km: float,
    duration_minutes: int,
    calories: int | None = None,
) -> dict[str, object]:
    payload: dict[str, object] = WorkoutPayloadFactory.build(
        kind="RUNNING",
        started_at=iso(started_at),
        duration_minutes=duration_minutes,
        distance_km=distance_km,
        calories=calories,
        details={},
    )
    response = await client.post(
        "/api/v2/workouts",
        headers=idempotent(headers),
        json=payload,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _create_gym(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    started_at: datetime,
    duration_minutes: int,
    calories: int | None,
) -> dict[str, object]:
    payload: dict[str, object] = WorkoutPayloadFactory.build(
        kind="GYM",
        started_at=iso(started_at),
        duration_minutes=duration_minutes,
        calories=calories,
        details={
            "exercises": [
                {
                    "name": "Присед",
                    "sets": [{"reps": 10, "weight_kg": 100}],
                }
            ]
        },
    )
    payload.pop("distance_km", None)
    response = await client.post(
        "/api/v2/workouts",
        headers=idempotent(headers),
        json=payload,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_rating_formula_window_categories_history_and_achievements(
    client: AsyncClient,
) -> None:
    user, headers = await register_user(client, city="Москва")
    await update_profile(client, headers, category="KMS")
    now = now_utc()

    await _create_running(
        client,
        headers,
        started_at=now - timedelta(hours=1),
        distance_km=5,
        duration_minutes=30,
    )
    await _create_gym(
        client,
        headers,
        started_at=now - timedelta(hours=2),
        duration_minutes=60,
        calories=300,
    )
    # Вне окна 90 дней: не должно влиять на текущий рейтинг.
    await _create_running(
        client,
        headers,
        started_at=now - timedelta(days=100),
        distance_km=100,
        duration_minutes=300,
    )
    # Ещё старше, но попадает в окно на первую дату истории (180 дней).
    await _create_running(
        client,
        headers,
        started_at=now - timedelta(days=200),
        distance_km=1,
        duration_minutes=10,
    )

    all_rating = await client.get(f"/api/v2/rankings/users/{user['username']}")
    assert all_rating.status_code == 200, all_rating.text
    body = all_rating.json()
    assert body["kind"] == "ALL"
    assert body["rating"] == 133
    assert body["position"] == 1
    assert body["title"] == {"name": "Любитель", "color": "#0369A1"}
    assert body["window_days"] == 90
    assert body["history_days"] == 180
    assert len(body["history"]) == 180
    assert body["history"][-1]["rating"] == 133
    assert body["history"][0]["rating"] > 0

    running = await client.get(
        f"/api/v2/rankings/users/{user['username']}",
        params={"kind": "RUNNING"},
    )
    assert running.status_code == 200, running.text
    running_body = running.json()
    assert running_body["kind"] == "RUNNING"
    assert running_body["rating"] == 78
    assert running_body["position"] == 1
    assert running_body["title"] == {"name": "Новичок", "color": "#6B7280"}

    achievements = {item["code"]: item for item in body["achievements"]}
    assert achievements["FIRST_WORKOUT"]["unlocked"] is True
    assert achievements["FIRST_WORKOUT"]["progress"] == 4.0
    assert achievements["DISTANCE_100"]["unlocked"] is True
    assert achievements["WORKOUTS_10"]["unlocked"] is False
    assert achievements["WORKOUTS_10"]["progress"] == 4.0
    assert achievements["WORKOUTS_10"]["target"] == 10.0

    filtered = await client.get(
        "/api/v2/rankings/leaderboard",
        params={"kind": "RUNNING"},
    )
    assert filtered.status_code == 200, filtered.text
    assert filtered.json()["items"][0]["rating"] == 78
    # История и позиция считаются по тем же окнам, что и таблица.
    assert filtered.json()["window_days"] == 90


async def test_leaderboard_filters_search_meta_and_pagination(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    suffix = uuid4().hex[:8]
    alice, alice_headers = await register_user(
        client,
        username=f"alice_{suffix}",
        city="Москва",
    )
    bob, bob_headers = await register_user(
        client,
        username=f"bob_{suffix}",
        city="Москва",
    )
    carol, carol_headers = await register_user(
        client,
        username=f"carol_{suffix}",
        city="Казань",
    )
    dave, _ = await register_user(
        client,
        username=f"dave_{suffix}",
        city="Москва",
    )
    inactive, inactive_headers = await register_user(
        client,
        username=f"inactive_{suffix}",
        city="Тверь",
    )
    await update_profile(
        client,
        alice_headers,
        last_name="Иванов",
        first_name="Иван",
        middle_name="Иванович",
        category="AMATEUR",
    )
    await update_profile(
        client,
        bob_headers,
        last_name="Петров",
        first_name="Пётр",
        category="KMS",
    )
    await update_profile(
        client,
        carol_headers,
        last_name="Сидорова",
        first_name="Анна",
        middle_name="Сергеевна",
        category="PROFESSIONAL",
    )
    now = now_utc()
    await _create_running(
        client,
        alice_headers,
        started_at=now - timedelta(hours=1),
        distance_km=10,
        duration_minutes=60,
    )
    await _create_running(
        client,
        bob_headers,
        started_at=now - timedelta(hours=1),
        distance_km=5,
        duration_minutes=30,
    )
    await _create_gym(
        client,
        bob_headers,
        started_at=now - timedelta(hours=2),
        duration_minutes=60,
        calories=300,
    )
    await _create_running(
        client,
        carol_headers,
        started_at=now - timedelta(hours=1),
        distance_km=20,
        duration_minutes=100,
    )
    await _create_running(
        client,
        inactive_headers,
        started_at=now - timedelta(hours=1),
        distance_km=50,
        duration_minutes=100,
    )
    await db_session.execute(
        update(UserORM).where(UserORM.id == UUID(str(inactive["id"]))).values(is_active=False)
    )
    await db_session.commit()

    leaderboard = await client.get("/api/v2/rankings/leaderboard")
    assert leaderboard.status_code == 200, leaderboard.text
    body = leaderboard.json()
    assert [(item["username"], item["rating"], item["position"]) for item in body["items"]] == [
        (carol["username"], 275, 1),
        (bob["username"], 133, 2),
        (alice["username"], 130, 3),
    ]
    assert body["window_days"] == 90
    assert all(item["user_id"] != dave["id"] for item in body["items"])
    assert all(item["user_id"] != inactive["id"] for item in body["items"])
    inactive_profile = await client.get(f"/api/v2/rankings/users/{inactive['username']}")
    assert inactive_profile.status_code == 404
    assert inactive_profile.json()["error_code"] == "USER_NOT_FOUND"
    assert body["items"][0]["category"] == {
        "code": "PROFESSIONAL",
        "name": "Профессионал",
    }
    assert body["items"][1]["title"] == {
        "name": "Любитель",
        "color": "#0369A1",
    }
    assert body["items"][2]["full_name"] == "Иванов Иван Иванович"

    kind_filtered = await client.get(
        "/api/v2/rankings/leaderboard",
        params={"kind": "RUNNING"},
    )
    assert kind_filtered.status_code == 200, kind_filtered.text
    assert [
        (item["username"], item["rating"], item["position"])
        for item in kind_filtered.json()["items"]
    ] == [
        (carol["username"], 275, 1),
        (alice["username"], 130, 2),
        (bob["username"], 78, 3),
    ]

    city_filtered = await client.get(
        "/api/v2/rankings/leaderboard",
        params={"city": "москва"},
    )
    assert city_filtered.status_code == 200, city_filtered.text
    assert [(item["username"], item["position"]) for item in city_filtered.json()["items"]] == [
        (bob["username"], 1),
        (alice["username"], 2),
    ]

    category_filtered = await client.get(
        "/api/v2/rankings/leaderboard",
        params={"category": "kms"},
    )
    assert category_filtered.status_code == 200, category_filtered.text
    assert [(item["username"], item["position"]) for item in category_filtered.json()["items"]] == [
        (bob["username"], 1)
    ]

    by_full_name = await client.get(
        "/api/v2/rankings/leaderboard",
        params={"q": "иван"},
    )
    assert by_full_name.status_code == 200, by_full_name.text
    assert [(item["username"], item["position"]) for item in by_full_name.json()["items"]] == [
        (alice["username"], 3)
    ]

    by_reverse_full_name = await client.get(
        "/api/v2/rankings/leaderboard",
        params={"q": "Иван Иванов"},
    )
    assert by_reverse_full_name.status_code == 200, by_reverse_full_name.text
    assert [
        (item["username"], item["position"]) for item in by_reverse_full_name.json()["items"]
    ] == [(alice["username"], 3)]

    by_name_parts = await client.get(
        "/api/v2/rankings/leaderboard",
        params={"q": "Иван Иванович"},
    )
    assert by_name_parts.status_code == 200, by_name_parts.text
    assert [(item["username"], item["position"]) for item in by_name_parts.json()["items"]] == [
        (alice["username"], 3)
    ]

    by_username = await client.get(
        "/api/v2/rankings/leaderboard",
        params={"q": str(alice["username"])},
    )
    assert by_username.json()["items"][0]["username"] == alice["username"]

    by_percent = await client.get(
        "/api/v2/rankings/leaderboard",
        params={"q": "%"},
    )
    assert by_percent.status_code == 200, by_percent.text
    assert by_percent.json()["items"] == []

    by_underscore = await client.get(
        "/api/v2/rankings/leaderboard",
        params={"q": "иван_"},
    )
    assert by_underscore.status_code == 200, by_underscore.text
    assert by_underscore.json()["items"] == []

    first_page = await client.get(
        "/api/v2/rankings/leaderboard",
        params={"limit": 2},
    )
    assert first_page.status_code == 200, first_page.text
    first_body = first_page.json()
    assert [item["username"] for item in first_body["items"]] == [
        carol["username"],
        bob["username"],
    ]
    assert first_body["has_more"] is True

    filtered_cursor = await client.get(
        "/api/v2/rankings/leaderboard",
        params={
            "limit": 2,
            "kind": "RUNNING",
            "cursor": first_body["next_cursor"],
        },
    )
    assert filtered_cursor.status_code == 400
    assert filtered_cursor.json()["error_code"] == "INVALID_CURSOR"

    search_cursor = await client.get(
        "/api/v2/rankings/leaderboard",
        params={
            "limit": 2,
            "q": "иван",
            "cursor": first_body["next_cursor"],
        },
    )
    assert search_cursor.status_code == 400

    second_page = await client.get(
        "/api/v2/rankings/leaderboard",
        params={"limit": 2, "cursor": first_body["next_cursor"]},
    )
    assert second_page.status_code == 200, second_page.text
    assert [item["username"] for item in second_page.json()["items"]] == [alice["username"]]

    meta = await client.get("/api/v2/rankings/meta")
    assert meta.status_code == 200, meta.text
    meta_body = meta.json()
    assert [item["code"] for item in meta_body["categories"]] == [
        "AMATEUR",
        "PROFESSIONAL",
        "KMS",
        "MS",
        "MSMK",
    ]
    assert "Москва" in meta_body["cities"]
    assert "Казань" in meta_body["cities"]
    assert "Тверь" not in meta_body["cities"]
    assert meta_body["window_days"] == 90
    assert meta_body["history_days"] == 180

    zero_user = await client.get(f"/api/v2/rankings/users/{dave['username']}")
    assert zero_user.status_code == 200, zero_user.text
    zero_body = zero_user.json()
    assert zero_body["rating"] == 0
    assert zero_body["position"] is None
    assert len(zero_body["history"]) == 180
    assert zero_body["history"][-1]["rating"] == 0
    assert zero_body["title"] == {"name": "Новичок", "color": "#6B7280"}

    unknown = await client.get("/api/v2/rankings/users/does-not-exist")
    assert unknown.status_code == 404
    assert unknown.json()["error_code"] == "USER_NOT_FOUND"

    invalid_kind = await client.get(
        "/api/v2/rankings/leaderboard",
        params={"kind": "SKIING"},
    )
    assert invalid_kind.status_code == 422

    invalid_limit = await client.get(
        "/api/v2/rankings/leaderboard",
        params={"limit": 0},
    )
    assert invalid_limit.status_code == 422

    invalid_cursor = await client.get(
        "/api/v2/rankings/leaderboard",
        params={"cursor": "not-a-cursor"},
    )
    assert invalid_cursor.status_code == 400
    assert invalid_cursor.json()["error_code"] == "INVALID_CURSOR"

    invalid_profile_kind = await client.get(
        f"/api/v2/rankings/users/{alice['username']}",
        params={"kind": "SKIING"},
    )
    assert invalid_profile_kind.status_code == 422


async def test_leaderboard_ties_are_ordered_by_user_id(client: AsyncClient) -> None:
    first, first_headers = await register_user(client)
    second, second_headers = await register_user(client)
    now = now_utc()
    await _create_running(
        client,
        first_headers,
        started_at=now - timedelta(hours=1),
        distance_km=5,
        duration_minutes=30,
    )
    await _create_running(
        client,
        second_headers,
        started_at=now - timedelta(hours=1),
        distance_km=5,
        duration_minutes=30,
    )

    response = await client.get("/api/v2/rankings/leaderboard")
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    expected_ids = sorted([UUID(str(first["id"])), UUID(str(second["id"]))])
    assert [item["rating"] for item in items] == [65, 65]
    assert [UUID(item["user_id"]) for item in items] == expected_ids
    assert [item["position"] for item in items] == [1, 2]


async def test_ranking_logs_do_not_contain_pii(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    alice, headers = await register_user(client, city="Москва")
    await update_profile(
        client,
        headers,
        last_name="Иванова",
        first_name="Алиса",
        middle_name="Петровна",
    )
    await _create_running(
        client,
        headers,
        started_at=now_utc() - timedelta(hours=1),
        distance_km=5,
        duration_minutes=30,
    )
    recorder = RecordingLogger()
    monkeypatch.setattr(dependencies_module, "logger", recorder)

    leaderboard = await client.get(
        "/api/v2/rankings/leaderboard",
        params={"q": "Алиса", "city": "Москва"},
    )
    assert leaderboard.status_code == 200, leaderboard.text
    profile = await client.get(f"/api/v2/rankings/users/{alice['username']}")
    assert profile.status_code == 200, profile.text
    meta = await client.get("/api/v2/rankings/meta")
    assert meta.status_code == 200, meta.text

    events = [event for event, _ in recorder.entries]
    for prefix in (
        "list_ranking_leaderboard",
        "get_ranking_profile",
        "get_ranking_meta",
    ):
        entering = f"{prefix}.entering"
        completed = f"{prefix}.completed"
        assert entering in events
        assert completed in events
        assert events.index(entering) < events.index(completed)

    serialized = repr(recorder.entries)
    for private_value in (
        str(alice["username"]),
        "Иванова",
        "Алиса",
        "Петровна",
        "Москва",
    ):
        assert private_value not in serialized
