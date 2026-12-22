# Уведомления: отклик, изменение события, inbox и напоминания.

from datetime import timedelta

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.application.use_cases.notifications import SendEventRemindersUseCase
from app.core.time import now_utc
from app.infrastructure.logging import get_logger
from app.infrastructure.persistence.repositories.notification_repository import (
    SqlNotificationRepository,
)
from app.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from app.infrastructure.tracing import get_tracer
from tests.integration.helpers import (
    create_event,
    get_sport_type_id,
    iso,
    register_user,
)


async def test_join_rejoin_and_update_notifications(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
) -> None:
    sport_type_id = await get_sport_type_id(client)
    event = await create_event(
        client,
        auth_headers,
        sport_type_id,
        max_participants=10,
    )
    participant, participant_headers = await register_user(client)

    joined = await client.post(
        f"/api/v2/events/{event['id']}/participants",
        headers=participant_headers,
    )
    assert joined.status_code == 201, joined.text
    repeated = await client.post(
        f"/api/v2/events/{event['id']}/participants",
        headers=participant_headers,
    )
    assert repeated.status_code == 200, repeated.text

    inbox = await client.get("/api/v2/notifications", headers=auth_headers)
    assert inbox.status_code == 200, inbox.text
    items = inbox.json()["items"]
    assert len(items) == 1
    assert items[0]["kind"] == "PARTICIPANT_JOINED"
    assert items[0]["event_id"] == event["id"]
    assert items[0]["payload"]["participant_user_id"] == participant["id"]

    left = await client.delete(
        f"/api/v2/events/{event['id']}/participants/me",
        headers=participant_headers,
    )
    assert left.status_code == 200, left.text
    rejoined = await client.post(
        f"/api/v2/events/{event['id']}/participants",
        headers=participant_headers,
    )
    assert rejoined.status_code == 200, rejoined.text
    after_rejoin = await client.get("/api/v2/notifications", headers=auth_headers)
    assert len(after_rejoin.json()["items"]) == 2

    updated = await client.patch(
        f"/api/v2/events/{event['id']}",
        headers=auth_headers,
        json={"name": "Изменённое событие"},
    )
    assert updated.status_code == 200, updated.text
    participant_inbox = await client.get(
        "/api/v2/notifications?unread_only=true",
        headers=participant_headers,
    )
    assert participant_inbox.status_code == 200, participant_inbox.text
    update_items = participant_inbox.json()["items"]
    assert len(update_items) == 1
    assert update_items[0]["kind"] == "EVENT_UPDATED"
    assert update_items[0]["payload"]["changed_fields"] == ["name"]

    noop = await client.patch(
        f"/api/v2/events/{event['id']}",
        headers=auth_headers,
        json={"name": "Изменённое событие"},
    )
    assert noop.status_code == 200, noop.text
    after_noop = await client.get(
        "/api/v2/notifications?unread_only=true",
        headers=participant_headers,
    )
    assert len(after_noop.json()["items"]) == 1

    notification_id = after_noop.json()["items"][0]["id"]
    read = await client.patch(
        f"/api/v2/notifications/{notification_id}/read",
        headers=participant_headers,
    )
    assert read.status_code == 200, read.text
    assert read.json()["read_at"] is not None

    count = await client.get(
        "/api/v2/notifications/unread-count",
        headers=participant_headers,
    )
    assert count.status_code == 200, count.text
    assert count.json()["unread_count"] == 0

    unread = await client.get(
        "/api/v2/notifications?unread_only=true",
        headers=participant_headers,
    )
    assert unread.json()["items"] == []

    read_all = await client.post(
        "/api/v2/notifications/read-all",
        headers=auth_headers,
    )
    assert read_all.status_code == 200, read_all.text
    assert read_all.json()["updated"] == 2
    author_unread = await client.get(
        "/api/v2/notifications",
        headers=auth_headers,
        params={"unread_only": True},
    )
    assert author_unread.json()["items"] == []


async def test_notification_pagination_and_foreign_access(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
) -> None:
    sport_type_id = await get_sport_type_id(client)
    first_event = await create_event(client, auth_headers, sport_type_id)
    second_event = await create_event(client, auth_headers, sport_type_id)
    participant, participant_headers = await register_user(client)
    for event in (first_event, second_event):
        joined = await client.post(
            f"/api/v2/events/{event['id']}/participants",
            headers=participant_headers,
        )
        assert joined.status_code == 201, joined.text

    first_page = await client.get(
        "/api/v2/notifications?limit=1",
        headers=auth_headers,
    )
    assert first_page.status_code == 200, first_page.text
    first_body = first_page.json()
    assert first_body["has_more"] is True
    assert first_body["next_cursor"] is not None

    second_page = await client.get(
        "/api/v2/notifications",
        headers=auth_headers,
        params={"limit": 1, "cursor": first_body["next_cursor"]},
    )
    assert second_page.status_code == 200, second_page.text
    assert second_page.json()["items"][0]["id"] != first_body["items"][0]["id"]

    mismatch = await client.get(
        "/api/v2/notifications",
        headers=auth_headers,
        params={
            "limit": 1,
            "unread_only": True,
            "cursor": first_body["next_cursor"],
        },
    )
    assert mismatch.status_code == 400
    assert mismatch.json()["error_code"] == "INVALID_CURSOR"

    missing = await client.patch(
        f"/api/v2/notifications/{first_body['items'][0]['id']}/read",
        headers=participant_headers,
    )
    assert missing.status_code == 404
    assert missing.json()["error_code"] == "NOTIFICATION_NOT_FOUND"


async def test_event_reminders_are_deduplicated(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    isolated_sessionmaker: async_sessionmaker,
) -> None:
    sport_type_id = await get_sport_type_id(client)
    now = now_utc()
    event = await create_event(
        client,
        auth_headers,
        sport_type_id,
        starts_at=iso(now + timedelta(hours=2)),
        ends_at=iso(now + timedelta(hours=3)),
    )
    _participant, participant_headers = await register_user(client)
    joined = await client.post(
        f"/api/v2/events/{event['id']}/participants",
        headers=participant_headers,
    )
    assert joined.status_code == 201, joined.text

    async with isolated_sessionmaker() as session:
        use_case = SendEventRemindersUseCase(
            notifications=SqlNotificationRepository(session),
            uow=SqlAlchemyUnitOfWork(session),
            logger=get_logger(__name__),
            tracer=get_tracer(),
        )
        first = await use_case.execute()
        second = await use_case.execute()

    assert first == 1
    assert second == 0
    inbox = await client.get(
        "/api/v2/notifications",
        headers=participant_headers,
    )
    assert inbox.status_code == 200, inbox.text
    items = inbox.json()["items"]
    assert [item["kind"] for item in items] == ["EVENT_REMINDER"]
