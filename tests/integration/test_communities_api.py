# Сообщества: CRUD, роли, владение и события сообщества.

from datetime import datetime
from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import app.infrastructure.persistence.repositories.community_repository as community_repo_module
import app.presentation.api.dependencies as dependencies_module
from app.infrastructure.persistence.models import UserORM
from tests.factories import CommunityPayloadFactory
from tests.integration.helpers import (
    create_event,
    get_sport_type_id,
    idempotent,
    register_user,
)


async def test_community_create_requires_idempotency_key(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v2/communities",
        json=CommunityPayloadFactory.build(name="Без ключа", kind="COMMUNITY"),
    )
    assert response.status_code == 400
    assert response.json()["error_code"] == "IDEMPOTENCY_KEY_REQUIRED"


async def test_cors_allows_client_headers(client: AsyncClient) -> None:
    response = await client.options(
        "/api/v2/communities",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": (
                "authorization,content-type,idempotency-key,x-request-id"
            ),
        },
    )
    assert response.status_code == 200
    allowed = response.headers.get("access-control-allow-headers", "").lower()
    assert "idempotency-key" in allowed
    assert "x-request-id" in allowed


async def _create_community(
    client: AsyncClient,
    headers: dict[str, str],
    **overrides: object,
) -> dict[str, object]:
    payload: dict[str, object] = CommunityPayloadFactory.build()
    payload.update(overrides)
    response = await client.post(
        "/api/v2/communities",
        headers=idempotent(headers),
        json=payload,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _set_user_active(
    sessionmaker: async_sessionmaker[AsyncSession],
    user_id: UUID,
    *,
    active: bool,
) -> None:
    async with sessionmaker() as session:
        await session.execute(update(UserORM).where(UserORM.id == user_id).values(is_active=active))
        await session.commit()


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


async def test_community_create_all_kinds(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
) -> None:
    created: dict[str, str] = {}
    for kind in ("GROUP", "COMMUNITY", "FEDERATION"):
        community = await _create_community(
            client,
            auth_headers,
            name=f"Kind {kind}",
            kind=kind,
        )
        assert community["kind"] == kind
        assert community["owner_id"] == registered_user["id"]
        created[kind] = str(community["id"])

        members = await client.get(f"/api/v2/communities/{community['id']}/members")
        assert members.status_code == 200, members.text
        assert [(item["user_id"], item["role"]) for item in members.json()["items"]] == [
            (registered_user["id"], "OWNER")
        ]

    for kind, community_id in created.items():
        listed = await client.get("/api/v2/communities", params={"kind": kind})
        assert listed.status_code == 200, listed.text
        assert [item["id"] for item in listed.json()["items"]] == [community_id]


async def test_admin_can_edit_and_remove_member_but_not_manage_roles_or_admins(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
) -> None:
    community = await _create_community(client, auth_headers)
    admin, admin_headers = await register_user(client)
    removable, removable_headers = await register_user(client)
    role_target, role_target_headers = await register_user(client)
    second_admin, second_admin_headers = await register_user(client)
    for headers in (
        admin_headers,
        removable_headers,
        role_target_headers,
        second_admin_headers,
    ):
        joined = await client.post(
            f"/api/v2/communities/{community['id']}/members",
            headers=headers,
        )
        assert joined.status_code == 201, joined.text
    for user in (admin, second_admin):
        promoted = await client.patch(
            f"/api/v2/communities/{community['id']}/members/{user['id']}",
            headers=auth_headers,
            json={"role": "ADMIN"},
        )
        assert promoted.status_code == 200, promoted.text

    description = f"Updated by admin {uuid4().hex}"
    updated = await client.patch(
        f"/api/v2/communities/{community['id']}",
        headers=admin_headers,
        json={"description": description},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["description"] == description

    removed = await client.delete(
        f"/api/v2/communities/{community['id']}/members/{removable['id']}",
        headers=admin_headers,
    )
    assert removed.status_code == 200, removed.text

    role_change = await client.patch(
        f"/api/v2/communities/{community['id']}/members/{role_target['id']}",
        headers=admin_headers,
        json={"role": "ADMIN"},
    )
    assert role_change.status_code == 403
    assert role_change.json()["error_code"] == "FORBIDDEN"

    delete_admin = await client.delete(
        f"/api/v2/communities/{community['id']}/members/{second_admin['id']}",
        headers=admin_headers,
    )
    assert delete_admin.status_code == 403
    assert delete_admin.json()["error_code"] == "FORBIDDEN"

    delete_owner = await client.delete(
        f"/api/v2/communities/{community['id']}/members/{registered_user['id']}",
        headers=admin_headers,
    )
    assert delete_owner.status_code == 409
    assert delete_owner.json()["error_code"] == "COMMUNITY_OWNER_CONFLICT"

    delete_community = await client.delete(
        f"/api/v2/communities/{community['id']}",
        headers=admin_headers,
    )
    assert delete_community.status_code == 403
    assert delete_community.json()["error_code"] == "FORBIDDEN"

    members = await client.get(f"/api/v2/communities/{community['id']}/members")
    assert members.status_code == 200, members.text
    member_ids = {item["user_id"] for item in members.json()["items"]}
    assert removable["id"] not in member_ids
    assert role_target["id"] in member_ids
    assert second_admin["id"] in member_ids


async def test_owner_cannot_be_removed_demoted_or_leave(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
) -> None:
    community = await _create_community(client, auth_headers)
    admin, admin_headers = await register_user(client)
    joined = await client.post(
        f"/api/v2/communities/{community['id']}/members",
        headers=admin_headers,
    )
    assert joined.status_code == 201, joined.text
    promoted = await client.patch(
        f"/api/v2/communities/{community['id']}/members/{admin['id']}",
        headers=auth_headers,
        json={"role": "ADMIN"},
    )
    assert promoted.status_code == 200, promoted.text

    owner_delete = await client.delete(
        f"/api/v2/communities/{community['id']}/members/{registered_user['id']}",
        headers=auth_headers,
    )
    assert owner_delete.status_code == 409
    assert owner_delete.json()["error_code"] == "COMMUNITY_OWNER_CONFLICT"
    admin_delete_owner = await client.delete(
        f"/api/v2/communities/{community['id']}/members/{registered_user['id']}",
        headers=admin_headers,
    )
    assert admin_delete_owner.status_code == 409
    assert admin_delete_owner.json()["error_code"] == "COMMUNITY_OWNER_CONFLICT"
    demote = await client.patch(
        f"/api/v2/communities/{community['id']}/members/{registered_user['id']}",
        headers=auth_headers,
        json={"role": "MEMBER"},
    )
    assert demote.status_code == 409
    assert demote.json()["error_code"] == "COMMUNITY_OWNER_CONFLICT"
    leave = await client.delete(
        f"/api/v2/communities/{community['id']}/members/me",
        headers=auth_headers,
    )
    assert leave.status_code == 409
    assert leave.json()["error_code"] == "COMMUNITY_OWNER_CONFLICT"

    members = await client.get(f"/api/v2/communities/{community['id']}/members")
    assert members.status_code == 200, members.text
    roles = {item["user_id"]: item["role"] for item in members.json()["items"]}
    assert roles[registered_user["id"]] == "OWNER"
    assert roles[admin["id"]] == "ADMIN"


async def test_transfer_ownership_rejects_self_non_member_and_inactive(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    isolated_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    community = await _create_community(client, auth_headers)
    member, member_headers = await register_user(client)
    joined = await client.post(
        f"/api/v2/communities/{community['id']}/members",
        headers=member_headers,
    )
    assert joined.status_code == 201, joined.text
    outsider, outsider_headers = await register_user(client)
    inactive, inactive_headers = await register_user(client)
    inactive_join = await client.post(
        f"/api/v2/communities/{community['id']}/members",
        headers=inactive_headers,
    )
    assert inactive_join.status_code == 201, inactive_join.text

    self_transfer = await client.post(
        f"/api/v2/communities/{community['id']}/ownership",
        headers=auth_headers,
        json={"new_owner_id": registered_user["id"]},
    )
    assert self_transfer.status_code == 422
    assert self_transfer.json()["error_code"] == "VALIDATION_ERROR"

    non_member_transfer = await client.post(
        f"/api/v2/communities/{community['id']}/ownership",
        headers=auth_headers,
        json={"new_owner_id": outsider["id"]},
    )
    assert non_member_transfer.status_code == 404
    assert non_member_transfer.json()["error_code"] == "COMMUNITY_MEMBERSHIP_NOT_FOUND"

    await _set_user_active(
        isolated_sessionmaker,
        UUID(str(inactive["id"])),
        active=False,
    )
    inactive_transfer = await client.post(
        f"/api/v2/communities/{community['id']}/ownership",
        headers=auth_headers,
        json={"new_owner_id": inactive["id"]},
    )
    assert inactive_transfer.status_code == 404
    assert inactive_transfer.json()["error_code"] == "COMMUNITY_MEMBERSHIP_NOT_FOUND"

    fetched = await client.get(f"/api/v2/communities/{community['id']}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["owner_id"] == registered_user["id"]
    members = await client.get(f"/api/v2/communities/{community['id']}/members")
    assert members.status_code == 200, members.text
    roles = {item["user_id"]: item["role"] for item in members.json()["items"]}
    assert roles == {
        registered_user["id"]: "OWNER",
        member["id"]: "MEMBER",
        inactive["id"]: "MEMBER",
    }


async def test_community_members_pagination_order_and_cursor(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    community = await _create_community(client, auth_headers)
    for _ in range(4):
        _member, member_headers = await register_user(client)
        joined = await client.post(
            f"/api/v2/communities/{community['id']}/members",
            headers=member_headers,
        )
        assert joined.status_code == 201, joined.text

    full = await client.get(
        f"/api/v2/communities/{community['id']}/members",
        params={"limit": 100},
    )
    assert full.status_code == 200, full.text
    full_body = full.json()
    assert full_body["has_more"] is False
    assert len(full_body["items"]) == 5
    assert full_body["items"] == sorted(
        full_body["items"],
        key=lambda item: (
            datetime.fromisoformat(item["created_at"]),
            UUID(item["user_id"]),
        ),
    )

    collected: list[str] = []
    cursor: str | None = None
    while True:
        params: dict[str, object] = {"limit": 2}
        if cursor is not None:
            params["cursor"] = cursor
        page = await client.get(
            f"/api/v2/communities/{community['id']}/members",
            params=params,
        )
        assert page.status_code == 200, page.text
        body = page.json()
        collected.extend(item["user_id"] for item in body["items"])
        if not body["has_more"]:
            assert body["next_cursor"] is None
            break
        assert body["next_cursor"] is not None
        cursor = body["next_cursor"]

    assert collected == [item["user_id"] for item in full_body["items"]]
    assert len(collected) == len(set(collected))


async def test_community_search_escapes_wildcards_and_ignores_case(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    percent = await _create_community(client, auth_headers, name="Club 100%")
    percent_distractor = await _create_community(
        client,
        auth_headers,
        name="Club 100X",
    )
    underscore = await _create_community(client, auth_headers, name="Club_One")
    underscore_distractor = await _create_community(
        client,
        auth_headers,
        name="ClubXOne",
    )
    mixed = await _create_community(client, auth_headers, name="Morning Runners")

    percent_result = await client.get("/api/v2/communities", params={"q": "100%"})
    assert percent_result.status_code == 200, percent_result.text
    percent_ids = [item["id"] for item in percent_result.json()["items"]]
    assert percent_ids == [percent["id"]]
    assert percent_distractor["id"] not in percent_ids

    underscore_result = await client.get(
        "/api/v2/communities",
        params={"q": "Club_One"},
    )
    assert underscore_result.status_code == 200, underscore_result.text
    underscore_ids = [item["id"] for item in underscore_result.json()["items"]]
    assert underscore_ids == [underscore["id"]]
    assert underscore_distractor["id"] not in underscore_ids

    for query in ("morning runners", "MORNING RUNNERS"):
        case_result = await client.get("/api/v2/communities", params={"q": query})
        assert case_result.status_code == 200, case_result.text
        assert [item["id"] for item in case_result.json()["items"]] == [mixed["id"]]


async def test_community_search_escapes_backslash(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    """INV-F-10/AC-13: `q` экранирует `\\`, не превращая его в wildcard-escape."""
    literal = await _create_community(client, auth_headers, name="Club\\One")
    distractor = await _create_community(client, auth_headers, name="ClubOne")

    found = await client.get("/api/v2/communities", params={"q": "Club\\One"})
    assert found.status_code == 200, found.text
    ids = [item["id"] for item in found.json()["items"]]
    assert ids == [literal["id"]]
    assert distractor["id"] not in ids


async def test_community_list_sorted_by_name(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    names = ["Sort Charlie", "Sort Alpha", "Sort Bravo"]
    for name in names:
        await _create_community(client, auth_headers, name=name)
    expected = sorted(names)

    listed = await client.get(
        "/api/v2/communities",
        params={"q": "Sort", "limit": 100},
    )
    assert listed.status_code == 200, listed.text
    assert [item["name"] for item in listed.json()["items"]] == expected

    collected: list[str] = []
    cursor: str | None = None
    while True:
        params: dict[str, object] = {"q": "Sort", "limit": 1}
        if cursor is not None:
            params["cursor"] = cursor
        page = await client.get("/api/v2/communities", params=params)
        assert page.status_code == 200, page.text
        body = page.json()
        collected.extend(item["name"] for item in body["items"])
        if not body["has_more"]:
            break
        cursor = body["next_cursor"]
    assert collected == expected
    assert len(collected) == len(set(collected))


async def test_event_survives_community_member_removal(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    sport_type_id = await get_sport_type_id(client)
    community = await _create_community(client, auth_headers)
    member, member_headers = await register_user(client)
    joined = await client.post(
        f"/api/v2/communities/{community['id']}/members",
        headers=member_headers,
    )
    assert joined.status_code == 201, joined.text
    event = await create_event(
        client,
        member_headers,
        sport_type_id,
        community_id=community["id"],
    )
    assert event["author_id"] == member["id"]
    assert event["community_id"] == community["id"]

    removed = await client.delete(
        f"/api/v2/communities/{community['id']}/members/{member['id']}",
        headers=auth_headers,
    )
    assert removed.status_code == 200, removed.text
    members = await client.get(f"/api/v2/communities/{community['id']}/members")
    assert members.status_code == 200, members.text
    assert member["id"] not in {item["user_id"] for item in members.json()["items"]}

    still_event = await client.get(f"/api/v2/events/{event['id']}")
    assert still_event.status_code == 200, still_event.text
    assert still_event.json()["author_id"] == member["id"]
    assert still_event.json()["community_id"] == community["id"]
    listed = await client.get(
        "/api/v2/events",
        params={"community_id": community["id"]},
    )
    assert listed.status_code == 200, listed.text
    assert [item["id"] for item in listed.json()["items"]] == [event["id"]]


async def test_event_community_id_cannot_be_changed_via_patch(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    sport_type_id = await get_sport_type_id(client)
    community = await _create_community(client, auth_headers)
    other_community = await _create_community(client, auth_headers)
    event = await create_event(
        client,
        auth_headers,
        sport_type_id,
        community_id=community["id"],
    )

    for payload in (
        {"community_id": other_community["id"]},
        {"community_id": None},
    ):
        patched = await client.patch(
            f"/api/v2/events/{event['id']}",
            headers=auth_headers,
            json=payload,
        )
        assert patched.status_code == 422
        assert patched.json()["error_code"] == "VALIDATION_ERROR"

    unchanged = await client.get(f"/api/v2/events/{event['id']}")
    assert unchanged.status_code == 200, unchanged.text
    assert unchanged.json()["community_id"] == community["id"]

    renamed = await client.patch(
        f"/api/v2/events/{event['id']}",
        headers=auth_headers,
        json={"name": f"{event['name']} renamed"},
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["community_id"] == community["id"]


async def test_community_filters_city_region_and_combination(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    """INV-F-10/AC-13: city/region с нормализацией и в сочетании с q/kind."""
    moscow_group = await _create_community(
        client,
        auth_headers,
        name="Filter Alpha Group",
        kind="GROUP",
        city="Москва",
        region="Московская область",
    )
    moscow_community = await _create_community(
        client,
        auth_headers,
        name="Filter Bravo Community",
        kind="COMMUNITY",
        city="Москва",
        region="Московская область",
    )
    spb = await _create_community(
        client,
        auth_headers,
        name="Filter Gamma",
        kind="FEDERATION",
        city="Санкт   Петербург",
        region="Ленинградская   область",
    )

    by_city = await client.get("/api/v2/communities", params={"city": "  МОСКВА  "})
    assert by_city.status_code == 200, by_city.text
    assert {item["id"] for item in by_city.json()["items"]} == {
        moscow_group["id"],
        moscow_community["id"],
    }

    normalized_city = await client.get(
        "/api/v2/communities",
        params={"city": "санкт петербург"},
    )
    assert normalized_city.status_code == 200, normalized_city.text
    assert [item["id"] for item in normalized_city.json()["items"]] == [spb["id"]]

    normalized_region = await client.get(
        "/api/v2/communities",
        params={"region": "  ленинградская   область  "},
    )
    assert normalized_region.status_code == 200, normalized_region.text
    assert [item["id"] for item in normalized_region.json()["items"]] == [spb["id"]]

    combined = await client.get(
        "/api/v2/communities",
        params={"q": "filter alpha", "kind": "GROUP", "city": "москва"},
    )
    assert combined.status_code == 200, combined.text
    assert [item["id"] for item in combined.json()["items"]] == [moscow_group["id"]]

    mismatched_region = await client.get(
        "/api/v2/communities",
        params={"city": "Москва", "region": "ленинградская область"},
    )
    assert mismatched_region.status_code == 200, mismatched_region.text
    assert mismatched_region.json()["items"] == []


async def test_community_kind_cannot_be_changed_via_patch(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    """INV-F-01/AC-22: `kind` задаётся при создании и не меняется через PATCH."""
    community = await _create_community(
        client,
        auth_headers,
        name="Immutable Kind",
        kind="GROUP",
    )
    for payload in (
        {"kind": "FEDERATION"},
        {"kind": "FEDERATION", "name": "Попытка изменить"},
    ):
        patched = await client.patch(
            f"/api/v2/communities/{community['id']}",
            headers=auth_headers,
            json=payload,
        )
        assert patched.status_code == 422
        assert patched.json()["error_code"] == "VALIDATION_ERROR"

    unchanged = await client.get(f"/api/v2/communities/{community['id']}")
    assert unchanged.status_code == 200, unchanged.text
    assert unchanged.json()["kind"] == "GROUP"
    assert unchanged.json()["name"] == "Immutable Kind"


async def test_member_role_patch_rejects_owner(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
) -> None:
    """AC-23/INV-F-05: назначить OWNER через PATCH участника нельзя."""
    community = await _create_community(client, auth_headers)
    member, member_headers = await register_user(client)
    joined = await client.post(
        f"/api/v2/communities/{community['id']}/members",
        headers=member_headers,
    )
    assert joined.status_code == 201, joined.text

    rejected = await client.patch(
        f"/api/v2/communities/{community['id']}/members/{member['id']}",
        headers=auth_headers,
        json={"role": "OWNER"},
    )
    assert rejected.status_code == 422
    assert rejected.json()["error_code"] == "VALIDATION_ERROR"

    members = await client.get(f"/api/v2/communities/{community['id']}/members")
    assert members.status_code == 200, members.text
    roles = {item["user_id"]: item["role"] for item in members.json()["items"]}
    assert roles == {
        registered_user["id"]: "OWNER",
        member["id"]: "MEMBER",
    }
    fetched = await client.get(f"/api/v2/communities/{community['id']}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["owner_id"] == registered_user["id"]


async def test_transfer_ownership_by_non_owner_is_forbidden(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
) -> None:
    """INV-F-07: передать владение может только владелец."""
    community = await _create_community(client, auth_headers)
    admin, admin_headers = await register_user(client)
    member, member_headers = await register_user(client)
    for headers in (admin_headers, member_headers):
        joined = await client.post(
            f"/api/v2/communities/{community['id']}/members",
            headers=headers,
        )
        assert joined.status_code == 201, joined.text
    promoted = await client.patch(
        f"/api/v2/communities/{community['id']}/members/{admin['id']}",
        headers=auth_headers,
        json={"role": "ADMIN"},
    )
    assert promoted.status_code == 200, promoted.text

    admin_transfer = await client.post(
        f"/api/v2/communities/{community['id']}/ownership",
        headers=admin_headers,
        json={"new_owner_id": member["id"]},
    )
    assert admin_transfer.status_code == 403
    assert admin_transfer.json()["error_code"] == "FORBIDDEN"

    member_transfer = await client.post(
        f"/api/v2/communities/{community['id']}/ownership",
        headers=member_headers,
        json={"new_owner_id": admin["id"]},
    )
    assert member_transfer.status_code == 403
    assert member_transfer.json()["error_code"] == "FORBIDDEN"

    fetched = await client.get(f"/api/v2/communities/{community['id']}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["owner_id"] == registered_user["id"]
    members = await client.get(f"/api/v2/communities/{community['id']}/members")
    assert members.status_code == 200, members.text
    assert {item["user_id"]: item["role"] for item in members.json()["items"]} == {
        registered_user["id"]: "OWNER",
        admin["id"]: "ADMIN",
        member["id"]: "MEMBER",
    }


async def test_community_members_of_missing_community_returns_404(
    client: AsyncClient,
) -> None:
    """`GET /communities/{id}/members` для несуществующего сообщества — 404."""
    missing = await client.get(f"/api/v2/communities/{uuid4()}/members")
    assert missing.status_code == 404
    assert missing.json()["error_code"] == "COMMUNITY_NOT_FOUND"


class RecordingLogger:
    def __init__(self) -> None:
        self.entries: list[tuple[str, dict[str, object]]] = []

    def info(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def warning(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def error(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))


async def test_community_use_cases_log_without_descriptions_or_pii(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    monkeypatch,
) -> None:
    """AC-24/INV-F-14: логи содержат id/kind, но не описания и персональные данные."""
    member, member_headers = await register_user(client)
    removable, removable_headers = await register_user(client)

    recorder = RecordingLogger()
    monkeypatch.setattr(dependencies_module, "logger", recorder)
    monkeypatch.setattr(community_repo_module, "logger", recorder)

    secret_name = f"Secret Community {uuid4().hex[:8]}"
    secret_description = f"Секретное описание {uuid4().hex}"
    updated_description = f"Обновлённое секретное описание {uuid4().hex}"
    secret_city = f"Секретный город {uuid4().hex[:8]}"
    community = await _create_community(
        client,
        auth_headers,
        name=secret_name,
        description=secret_description,
        city=secret_city,
    )

    detail = await client.get(f"/api/v2/communities/{community['id']}")
    assert detail.status_code == 200, detail.text
    listed = await client.get("/api/v2/communities", params={"q": secret_name})
    assert listed.status_code == 200, listed.text
    members = await client.get(f"/api/v2/communities/{community['id']}/members")
    assert members.status_code == 200, members.text
    updated = await client.patch(
        f"/api/v2/communities/{community['id']}",
        headers=auth_headers,
        json={"description": updated_description},
    )
    assert updated.status_code == 200, updated.text
    for headers in (member_headers, removable_headers):
        joined = await client.post(
            f"/api/v2/communities/{community['id']}/members",
            headers=headers,
        )
        assert joined.status_code == 201, joined.text
    promoted = await client.patch(
        f"/api/v2/communities/{community['id']}/members/{member['id']}",
        headers=auth_headers,
        json={"role": "ADMIN"},
    )
    assert promoted.status_code == 200, promoted.text
    transferred = await client.post(
        f"/api/v2/communities/{community['id']}/ownership",
        headers=auth_headers,
        json={"new_owner_id": member["id"]},
    )
    assert transferred.status_code == 200, transferred.text
    removed = await client.delete(
        f"/api/v2/communities/{community['id']}/members/{removable['id']}",
        headers=member_headers,
    )
    assert removed.status_code == 200, removed.text
    left = await client.delete(
        f"/api/v2/communities/{community['id']}/members/me",
        headers=auth_headers,
    )
    assert left.status_code == 200, left.text
    deleted = await client.delete(
        f"/api/v2/communities/{community['id']}",
        headers=member_headers,
    )
    assert deleted.status_code == 200, deleted.text

    event_names = [name for name, _ in recorder.entries]
    expected_entering = (
        "create_community.entering",
        "get_community.entering",
        "list_communities.entering",
        "list_community_members.entering",
        "update_community.entering",
        "join_community.entering",
        "update_community_member_role.entering",
        "transfer_community_ownership.entering",
        "remove_community_member.entering",
        "leave_community.entering",
        "delete_community.entering",
    )
    for entering in expected_entering:
        completed = entering.replace(".entering", ".completed")
        assert entering in event_names
        assert completed in event_names
        assert event_names.index(entering) < event_names.index(completed)

    allowed_keys = {
        "user_id",
        "community_id",
        "kind",
        "limit",
        "has_query",
        "result_count",
        "has_more",
        "created",
        "target_user_id",
        "new_owner_id",
        "changed_fields",
        "owner_id",
        "found",
        "deleted",
    }
    forbidden_values = {
        secret_name,
        secret_description,
        updated_description,
        secret_city,
        str(registered_user["email"]),
        str(registered_user["username"]),
        str(member["email"]),
        str(member["username"]),
        str(removable["email"]),
        str(removable["username"]),
    }
    for _, fields in recorder.entries:
        assert fields.keys() <= allowed_keys
        rendered = str(fields)
        assert all(secret not in rendered for secret in forbidden_values)
