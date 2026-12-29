# FEAT-015: админка коэффициентов, категорий и титулов.

from datetime import timedelta
from uuid import UUID, uuid4

from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import now_utc
from app.infrastructure.persistence.models import UserORM
from tests.factories import WorkoutPayloadFactory
from tests.integration.helpers import idempotent, iso, register_user


async def _create_running(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    distance_km: float,
    duration_minutes: int,
) -> dict[str, object]:
    response = await client.post(
        "/api/v2/workouts",
        headers=idempotent(headers),
        json=WorkoutPayloadFactory.build(
            kind="RUNNING",
            started_at=iso(now_utc() - timedelta(hours=1)),
            duration_minutes=duration_minutes,
            distance_km=distance_km,
            calories=None,
            details={},
        ),
    )
    assert response.status_code == 201, response.text
    return response.json()


def _grant_admin(app: FastAPI, username: str) -> None:
    app.state.settings.admin_usernames = username


async def test_admin_access_and_overview(
    client: AsyncClient,
    app: FastAPI,
    db_session: AsyncSession,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
) -> None:
    unauthorized = await client.get("/api/v2/admin/overview")
    assert unauthorized.status_code == 401
    assert unauthorized.json()["error_code"] == "NOT_AUTHENTICATED"

    forbidden = await client.get("/api/v2/admin/overview", headers=auth_headers)
    assert forbidden.status_code == 403
    assert forbidden.json()["error_code"] == "ADMIN_REQUIRED"

    me = await client.get("/api/v2/user/me", headers=auth_headers)
    assert me.status_code == 200, me.text
    assert me.json()["is_admin"] is False

    _grant_admin(app, str(registered_user["username"]))
    admin_me = await client.get("/api/v2/user/me", headers=auth_headers)
    assert admin_me.status_code == 200, admin_me.text
    assert admin_me.json()["is_admin"] is True

    before = await client.get("/api/v2/admin/overview", headers=auth_headers)
    assert before.status_code == 200, before.text
    before_body = before.json()

    inactive, _ = await register_user(client)
    await db_session.execute(
        update(UserORM).where(UserORM.id == UUID(str(inactive["id"]))).values(is_active=False)
    )
    await db_session.commit()

    overview = await client.get("/api/v2/admin/overview", headers=auth_headers)
    assert overview.status_code == 200, overview.text
    body = overview.json()
    assert body["users_count"] == before_body["users_count"] + 1
    assert body["active_users_count"] == before_body["active_users_count"]


async def test_admin_sport_fields_crud_and_rating_effect(
    client: AsyncClient,
    app: FastAPI,
) -> None:
    alice, headers = await register_user(client)
    _grant_admin(app, str(alice["username"]))
    await _create_running(client, headers, distance_km=5, duration_minutes=30)

    before = await client.get("/api/v2/rankings/leaderboard", params={"kind": "RUNNING"})
    assert before.status_code == 200, before.text
    assert before.json()["items"][0]["rating"] == 65

    fields = await client.get(
        "/api/v2/admin/sport-fields",
        headers=headers,
        params={"sport": "RUNNING"},
    )
    assert fields.status_code == 200, fields.text
    distance = next(item for item in fields.json()["items"] if item["metric"] == "distance_km")
    assert distance["coefficient"] == 10.0

    patched = await client.patch(
        f"/api/v2/admin/sport-fields/{distance['id']}",
        headers=headers,
        json={"coefficient": 20},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["coefficient"] == 20.0

    after = await client.get("/api/v2/rankings/leaderboard", params={"kind": "RUNNING"})
    assert after.status_code == 200, after.text
    assert after.json()["items"][0]["rating"] == 115

    added = await client.post(
        "/api/v2/admin/sport-fields",
        headers=headers,
        json={
            "sport": "RUNNING",
            "metric": "average_heart_rate",
            "coefficient": 0.01,
        },
    )
    assert added.status_code == 201, added.text
    added_body = added.json()
    assert added_body["metric"] == "average_heart_rate"

    duplicate = await client.post(
        "/api/v2/admin/sport-fields",
        headers=headers,
        json={
            "sport": "RUNNING",
            "metric": "average_heart_rate",
            "coefficient": 0.01,
        },
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error_code"] == "RATING_FIELD_EXISTS"

    invalid = await client.post(
        "/api/v2/admin/sport-fields",
        headers=headers,
        json={"sport": "RUNNING", "metric": "duration_minutes", "coefficient": -1},
    )
    assert invalid.status_code == 422
    assert invalid.json()["error_code"] == "VALIDATION_ERROR"

    deleted = await client.delete(
        f"/api/v2/admin/sport-fields/{added_body['id']}",
        headers=headers,
    )
    assert deleted.status_code == 200
    missing = await client.delete(
        f"/api/v2/admin/sport-fields/{added_body['id']}",
        headers=headers,
    )
    assert missing.status_code == 404
    assert missing.json()["error_code"] == "RATING_FIELD_NOT_FOUND"


async def test_admin_categories_crud_and_profile_coefficient(
    client: AsyncClient,
    app: FastAPI,
) -> None:
    alice, headers = await register_user(client)
    _grant_admin(app, str(alice["username"]))
    await _create_running(client, headers, distance_km=5, duration_minutes=30)

    before = await client.get("/api/v2/rankings/leaderboard")
    assert before.json()["items"][0]["rating"] == 65

    created = await client.post(
        "/api/v2/admin/categories",
        headers=headers,
        json={"code": "custom_kms", "name": "Особая категория", "coefficient": 2},
    )
    assert created.status_code == 201, created.text
    category = created.json()
    assert category["code"] == "CUSTOM_KMS"
    assert category["coefficient"] == 2.0

    duplicate = await client.post(
        "/api/v2/admin/categories",
        headers=headers,
        json={"code": "custom_kms", "name": "Другая", "coefficient": 2},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error_code"] == "PARTICIPANT_CATEGORY_EXISTS"

    patched = await client.patch(
        f"/api/v2/admin/categories/{category['id']}",
        headers=headers,
        json={"name": "Особая категория 2", "coefficient": 2.5},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["name"] == "Особая категория 2"
    assert patched.json()["coefficient"] == 2.5

    profile = await client.patch(
        "/api/v2/user/profile",
        headers=headers,
        json={"category": "CUSTOM_KMS"},
    )
    assert profile.status_code == 200, profile.text
    assert profile.json()["category"]["code"] == "CUSTOM_KMS"

    after = await client.get("/api/v2/rankings/leaderboard")
    assert after.json()["items"][0]["rating"] == 163

    in_use = await client.delete(
        f"/api/v2/admin/categories/{category['id']}",
        headers=headers,
    )
    assert in_use.status_code == 409
    assert in_use.json()["error_code"] == "PARTICIPANT_CATEGORY_IN_USE"

    unused = await client.post(
        "/api/v2/admin/categories",
        headers=headers,
        json={
            "code": f"unused_{uuid4().hex[:8]}",
            "name": f"Неиспользуемая {uuid4().hex[:8]}",
            "coefficient": 1.1,
        },
    )
    assert unused.status_code == 201, unused.text
    deleted = await client.delete(
        f"/api/v2/admin/categories/{unused.json()['id']}",
        headers=headers,
    )
    assert deleted.status_code == 200

    missing = await client.delete(
        f"/api/v2/admin/categories/{UUID(int=0)}",
        headers=headers,
    )
    assert missing.status_code == 404
    assert missing.json()["error_code"] == "PARTICIPANT_CATEGORY_NOT_FOUND"


async def test_admin_rating_titles_crud_and_leaderboard_color(
    client: AsyncClient,
    app: FastAPI,
) -> None:
    alice, headers = await register_user(client)
    _grant_admin(app, str(alice["username"]))
    await _create_running(client, headers, distance_km=5, duration_minutes=30)

    titles = await client.get(
        "/api/v2/admin/rating-titles",
        headers=headers,
        params={"sport": "RUNNING"},
    )
    assert titles.status_code == 200, titles.text
    by_points = {item["min_points"]: item for item in titles.json()["items"]}
    assert by_points[0]["title"] == "Новичок"
    assert by_points[100]["title"] == "Любитель"

    all_titles = await client.get(
        "/api/v2/admin/rating-titles",
        headers=headers,
        params={"sport": "ALL"},
    )
    assert all_titles.status_code == 200, all_titles.text
    all_amateur = next(item for item in all_titles.json()["items"] if item["min_points"] == 100)
    recolored = await client.patch(
        f"/api/v2/admin/rating-titles/{all_amateur['id']}",
        headers=headers,
        json={"color": "#112233"},
    )
    assert recolored.status_code == 200, recolored.text
    assert recolored.json()["color"] == "#112233"

    leaderboard = await client.get("/api/v2/rankings/leaderboard")
    assert leaderboard.status_code == 200, leaderboard.text
    item = leaderboard.json()["items"][0]
    assert item["rating"] == 65
    assert item["title"] == {"name": "Новичок", "color": "#6B7280"}

    # Рейтинг 65 попадает в тир «Новичок»; меняем его цвет и проверяем ответ.
    all_novice = next(item for item in all_titles.json()["items"] if item["min_points"] == 0)
    recolored_novice = await client.patch(
        f"/api/v2/admin/rating-titles/{all_novice['id']}",
        headers=headers,
        json={"color": "#abcdef"},
    )
    assert recolored_novice.status_code == 200, recolored_novice.text
    assert recolored_novice.json()["color"] == "#ABCDEF"
    leaderboard = await client.get("/api/v2/rankings/leaderboard")
    assert leaderboard.json()["items"][0]["title"] == {
        "name": "Новичок",
        "color": "#ABCDEF",
    }
    profile = await client.get(f"/api/v2/rankings/users/{alice['username']}")
    assert profile.status_code == 200, profile.text
    assert profile.json()["title"] == {
        "name": "Новичок",
        "color": "#ABCDEF",
    }

    created = await client.post(
        "/api/v2/admin/rating-titles",
        headers=headers,
        json={
            "sport": "RUNNING",
            "title": "Тестовый титул",
            "color": "#123abc",
            "min_points": 9000,
        },
    )
    assert created.status_code == 201, created.text
    created_body = created.json()
    assert created_body["color"] == "#123ABC"

    duplicate = await client.post(
        "/api/v2/admin/rating-titles",
        headers=headers,
        json={
            "sport": "RUNNING",
            "title": "Другой титул",
            "color": "#123ABC",
            "min_points": 9000,
        },
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error_code"] == "RATING_TITLE_EXISTS"

    invalid = await client.post(
        "/api/v2/admin/rating-titles",
        headers=headers,
        json={
            "sport": "RUNNING",
            "title": "Плохой цвет",
            "color": "red",
            "min_points": 10000,
        },
    )
    assert invalid.status_code == 422
    assert invalid.json()["error_code"] == "VALIDATION_ERROR"

    negative_points = await client.post(
        "/api/v2/admin/rating-titles",
        headers=headers,
        json={
            "sport": "RUNNING",
            "title": "Отрицательный порог",
            "color": "#123ABC",
            "min_points": -1,
        },
    )
    assert negative_points.status_code == 422
    assert negative_points.json()["error_code"] == "VALIDATION_ERROR"

    deleted = await client.delete(
        f"/api/v2/admin/rating-titles/{created_body['id']}",
        headers=headers,
    )
    assert deleted.status_code == 200
    missing = await client.delete(
        f"/api/v2/admin/rating-titles/{created_body['id']}",
        headers=headers,
    )
    assert missing.status_code == 404
    assert missing.json()["error_code"] == "RATING_TITLE_NOT_FOUND"
