# Сообщества: CRUD, роли, владение и события сообщества.

from uuid import uuid4

from httpx import AsyncClient

from tests.integration.helpers import (
    create_event,
    get_sport_type_id,
    idempotent,
    register_user,
)


async def test_community_create_requires_idempotency_key(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v2/communities",
        json={"name": "Без ключа", "kind": "COMMUNITY"},
    )
    assert response.status_code == 400
    assert response.json()["error_code"] == "IDEMPOTENCY_KEY_REQUIRED"


async def test_cors_allows_idempotency_key(client: AsyncClient) -> None:
    response = await client.options(
        "/api/v2/communities",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type,idempotency-key",
        },
    )
    assert response.status_code == 200
    allowed = response.headers.get("access-control-allow-headers", "").lower()
    assert "idempotency-key" in allowed


async def _create_community(
    client: AsyncClient,
    headers: dict[str, str],
    **overrides: object,
) -> dict[str, object]:
    payload: dict[str, object] = {
        "name": f"Сообщество {uuid4().hex[:8]}",
        "description": "Тестовое сообщество",
        "kind": "COMMUNITY",
        "city": "Москва",
    }
    payload.update(overrides)
    response = await client.post(
        "/api/v2/communities",
        headers=idempotent(headers),
        json=payload,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_community_list_cursor_binds_filters(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    await _create_community(client, auth_headers, name="AAA")
    await _create_community(client, auth_headers, name="BBB")
    first = await client.get("/api/v2/communities", params={"limit": 1})
    assert first.status_code == 200, first.text
    assert first.json()["has_more"] is True

    changed = await client.get(
        "/api/v2/communities",
        params={
            "limit": 1,
            "q": "AAA",
            "cursor": first.json()["next_cursor"],
        },
    )
    assert changed.status_code == 400
    assert changed.json()["error_code"] == "INVALID_CURSOR"


async def test_community_long_name_cursor_roundtrip(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    await _create_community(client, auth_headers, name=("汉" * 149) + "A")
    await _create_community(client, auth_headers, name=("汉" * 149) + "B")
    first = await client.get("/api/v2/communities", params={"limit": 1})
    assert first.status_code == 200, first.text
    assert first.json()["has_more"] is True

    second = await client.get(
        "/api/v2/communities",
        params={
            "limit": 1,
            "cursor": first.json()["next_cursor"],
        },
    )
    assert second.status_code == 200, second.text
    assert len(second.json()["items"]) == 1


async def test_community_crud_membership_and_search(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
) -> None:
    community = await _create_community(
        client,
        auth_headers,
        name="Бегуны Москвы",
        kind="GROUP",
    )
    assert community["owner_id"] == registered_user["id"]
    assert community["members_count"] == 1

    public = await client.get(f"/api/v2/communities/{community['id']}")
    assert public.status_code == 200, public.text
    assert public.json()["name"] == "Бегуны Москвы"

    found = await client.get("/api/v2/communities", params={"q": "Бегуны"})
    assert found.status_code == 200, found.text
    assert [item["id"] for item in found.json()["items"]] == [community["id"]]

    member, member_headers = await register_user(client)
    joined = await client.post(
        f"/api/v2/communities/{community['id']}/members",
        headers=member_headers,
    )
    assert joined.status_code == 201, joined.text
    assert joined.json()["role"] == "MEMBER"
    repeated = await client.post(
        f"/api/v2/communities/{community['id']}/members",
        headers=member_headers,
    )
    assert repeated.status_code == 200, repeated.text

    members = await client.get(f"/api/v2/communities/{community['id']}/members")
    assert members.status_code == 200, members.text
    assert {item["user_id"] for item in members.json()["items"]} == {
        registered_user["id"],
        member["id"],
    }
    assert (await client.get(f"/api/v2/communities/{community['id']}")).json()["members_count"] == 2

    owner_leave = await client.delete(
        f"/api/v2/communities/{community['id']}/members/me",
        headers=auth_headers,
    )
    assert owner_leave.status_code == 409
    assert owner_leave.json()["error_code"] == "COMMUNITY_OWNER_CONFLICT"

    left = await client.delete(
        f"/api/v2/communities/{community['id']}/members/me",
        headers=member_headers,
    )
    assert left.status_code == 200, left.text
    left_again = await client.delete(
        f"/api/v2/communities/{community['id']}/members/me",
        headers=member_headers,
    )
    assert left_again.status_code == 404
    assert left_again.json()["error_code"] == "COMMUNITY_MEMBERSHIP_NOT_FOUND"

    updated = await client.patch(
        f"/api/v2/communities/{community['id']}",
        headers=auth_headers,
        json={"description": None, "city": "Казань"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["description"] is None
    assert updated.json()["city"] == "Казань"


async def test_community_roles_and_ownership_transfer(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
) -> None:
    community = await _create_community(client, auth_headers)
    member, member_headers = await register_user(client)
    removable, removable_headers = await register_user(client)
    joined = await client.post(
        f"/api/v2/communities/{community['id']}/members",
        headers=member_headers,
    )
    assert joined.status_code == 201, joined.text
    removable_joined = await client.post(
        f"/api/v2/communities/{community['id']}/members",
        headers=removable_headers,
    )
    assert removable_joined.status_code == 201, removable_joined.text

    removed = await client.delete(
        f"/api/v2/communities/{community['id']}/members/{removable['id']}",
        headers=auth_headers,
    )
    assert removed.status_code == 200, removed.text
    after_remove = await client.get(f"/api/v2/communities/{community['id']}/members")
    assert removable["id"] not in {item["user_id"] for item in after_remove.json()["items"]}

    promoted = await client.patch(
        f"/api/v2/communities/{community['id']}/members/{member['id']}",
        headers=auth_headers,
        json={"role": "ADMIN"},
    )
    assert promoted.status_code == 200, promoted.text
    assert promoted.json()["role"] == "ADMIN"

    owner_target = await client.patch(
        f"/api/v2/communities/{community['id']}/members/{registered_user['id']}",
        headers=auth_headers,
        json={"role": "MEMBER"},
    )
    assert owner_target.status_code == 409
    assert owner_target.json()["error_code"] == "COMMUNITY_OWNER_CONFLICT"

    forbidden = await client.patch(
        f"/api/v2/communities/{community['id']}/members/{member['id']}",
        headers=member_headers,
        json={"role": "MEMBER"},
    )
    assert forbidden.status_code == 403

    transferred = await client.post(
        f"/api/v2/communities/{community['id']}/ownership",
        headers=auth_headers,
        json={"new_owner_id": member["id"]},
    )
    assert transferred.status_code == 200, transferred.text
    assert transferred.json()["owner_id"] == member["id"]

    members = await client.get(f"/api/v2/communities/{community['id']}/members")
    roles = {item["user_id"]: item["role"] for item in members.json()["items"]}
    assert roles[registered_user["id"]] == "ADMIN"
    assert roles[member["id"]] == "OWNER"

    deleted = await client.delete(
        f"/api/v2/communities/{community['id']}",
        headers=member_headers,
    )
    assert deleted.status_code == 200, deleted.text
    missing = await client.get(f"/api/v2/communities/{community['id']}")
    assert missing.status_code == 404
    assert missing.json()["error_code"] == "COMMUNITY_NOT_FOUND"


async def test_community_events_and_community_filter(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
) -> None:
    sport_type_id = await get_sport_type_id(client)
    community = await _create_community(client, auth_headers)

    event = await create_event(
        client,
        auth_headers,
        sport_type_id,
        community_id=community["id"],
    )
    assert event["community_id"] == community["id"]
    assert event["community_name"] == community["name"]

    outsider, outsider_headers = await register_user(client)
    forbidden_event = await client.post(
        "/api/v2/events",
        headers=outsider_headers,
        json={
            "name": "Чужое событие",
            "description": "Нельзя",
            "sport_type_id": sport_type_id,
            "access_type": "OPEN",
            "starts_at": "2030-01-02T10:00:00Z",
            "ends_at": "2030-01-02T11:00:00Z",
            "address": "Москва",
            "latitude": 55.7,
            "longitude": 37.6,
            "community_id": community["id"],
        },
    )
    assert forbidden_event.status_code == 403
    assert forbidden_event.json()["error_code"] == "FORBIDDEN"

    listed = await client.get(
        "/api/v2/events",
        params={"community_id": community["id"]},
    )
    assert listed.status_code == 200, listed.text
    assert [item["id"] for item in listed.json()["items"]] == [event["id"]]

    missing_filter = await client.get(
        "/api/v2/events",
        params={"community_id": str(uuid4())},
    )
    assert missing_filter.status_code == 200
    assert missing_filter.json()["items"] == []

    deleted = await client.delete(
        f"/api/v2/communities/{community['id']}",
        headers=auth_headers,
    )
    assert deleted.status_code == 200, deleted.text
    still_event = await client.get(f"/api/v2/events/{event['id']}")
    assert still_event.status_code == 200
    assert still_event.json()["community_id"] is None
