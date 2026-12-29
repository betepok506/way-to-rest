# Уведомления: отклик, изменение события, inbox и напоминания.

from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import app.application.use_cases.notifications as notification_use_cases_module
from app.application.use_cases.notifications import (
    GetUnreadNotificationCountUseCase,
    ListNotificationsUseCase,
    MarkAllNotificationsReadUseCase,
    MarkNotificationReadUseCase,
    SendEventRemindersUseCase,
)
from app.core.exceptions import InfraError
from app.core.time import now_utc, parse_iso
from app.infrastructure.logging import get_logger
from app.infrastructure.persistence.models import (
    EventParticipantORM,
    NotificationORM,
    UserORM,
)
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


async def _run_reminders(sessionmaker: async_sessionmaker[AsyncSession]) -> int:
    async with sessionmaker() as session:
        use_case = SendEventRemindersUseCase(
            notifications=SqlNotificationRepository(session),
            uow=SqlAlchemyUnitOfWork(session),
            logger=get_logger(__name__),
            tracer=get_tracer(),
        )
        return await use_case.execute()


async def _notification_kinds(
    sessionmaker: async_sessionmaker[AsyncSession],
    user_id: UUID,
) -> list[str]:
    async with sessionmaker() as session:
        result = await session.execute(
            select(NotificationORM.kind).where(NotificationORM.user_id == user_id)
        )
        return list(result.scalars().all())


async def _set_user_active(
    sessionmaker: async_sessionmaker[AsyncSession],
    user_id: UUID,
    *,
    active: bool,
) -> None:
    async with sessionmaker() as session:
        await session.execute(update(UserORM).where(UserORM.id == user_id).values(is_active=active))
        await session.commit()


async def _delete_user(
    sessionmaker: async_sessionmaker[AsyncSession],
    user_id: UUID,
) -> None:
    async with sessionmaker() as session:
        await session.execute(delete(UserORM).where(UserORM.id == user_id))
        await session.commit()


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
    isolated_sessionmaker: async_sessionmaker[AsyncSession],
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

    first = await _run_reminders(isolated_sessionmaker)
    second = await _run_reminders(isolated_sessionmaker)

    assert first == 1
    assert second == 0
    inbox = await client.get(
        "/api/v2/notifications",
        headers=participant_headers,
    )
    assert inbox.status_code == 200, inbox.text
    items = inbox.json()["items"]
    assert [item["kind"] for item in items] == ["EVENT_REMINDER"]


async def test_self_join_does_not_notify_author(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
) -> None:
    sport_type_id = await get_sport_type_id(client)
    event = await create_event(client, auth_headers, sport_type_id)

    own_join = await client.post(
        f"/api/v2/events/{event['id']}/participants",
        headers=auth_headers,
    )
    assert own_join.status_code == 201, own_join.text
    inbox = await client.get("/api/v2/notifications", headers=auth_headers)
    assert inbox.status_code == 200, inbox.text
    assert inbox.json()["items"] == []

    participant, participant_headers = await register_user(client)
    joined = await client.post(
        f"/api/v2/events/{event['id']}/participants",
        headers=participant_headers,
    )
    assert joined.status_code == 201, joined.text
    after_other_join = await client.get("/api/v2/notifications", headers=auth_headers)
    assert after_other_join.status_code == 200, after_other_join.text
    items = after_other_join.json()["items"]
    assert len(items) == 1
    assert items[0]["kind"] == "PARTICIPANT_JOINED"
    assert items[0]["payload"]["participant_user_id"] == participant["id"]


async def test_event_update_notifies_only_going_participants(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
) -> None:
    sport_type_id = await get_sport_type_id(client)
    event = await create_event(client, auth_headers, sport_type_id)
    author_join = await client.post(
        f"/api/v2/events/{event['id']}/participants",
        headers=auth_headers,
    )
    assert author_join.status_code == 201, author_join.text

    _going, going_headers = await register_user(client)
    going_join = await client.post(
        f"/api/v2/events/{event['id']}/participants",
        headers=going_headers,
    )
    assert going_join.status_code == 201, going_join.text

    _cancelled, cancelled_headers = await register_user(client)
    cancelled_join = await client.post(
        f"/api/v2/events/{event['id']}/participants",
        headers=cancelled_headers,
    )
    assert cancelled_join.status_code == 201, cancelled_join.text
    left = await client.delete(
        f"/api/v2/events/{event['id']}/participants/me",
        headers=cancelled_headers,
    )
    assert left.status_code == 200, left.text

    updated = await client.patch(
        f"/api/v2/events/{event['id']}",
        headers=auth_headers,
        json={"name": f"{event['name']} updated"},
    )
    assert updated.status_code == 200, updated.text

    going_inbox = await client.get(
        "/api/v2/notifications",
        headers=going_headers,
    )
    assert going_inbox.status_code == 200, going_inbox.text
    going_updates = [
        item for item in going_inbox.json()["items"] if item["kind"] == "EVENT_UPDATED"
    ]
    assert len(going_updates) == 1
    assert going_updates[0]["payload"]["changed_fields"] == ["name"]

    for headers in (auth_headers, cancelled_headers):
        inbox = await client.get("/api/v2/notifications", headers=headers)
        assert inbox.status_code == 200, inbox.text
        kinds = [item["kind"] for item in inbox.json()["items"]]
        assert "EVENT_UPDATED" not in kinds


async def test_inactive_recipient_does_not_get_notifications(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    isolated_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    sport_type_id = await get_sport_type_id(client)

    author = registered_user
    author_event = await create_event(client, auth_headers, sport_type_id)
    await _set_user_active(
        isolated_sessionmaker,
        UUID(str(author["id"])),
        active=False,
    )
    _participant, participant_headers = await register_user(client)
    joined = await client.post(
        f"/api/v2/events/{author_event['id']}/participants",
        headers=participant_headers,
    )
    assert joined.status_code == 201, joined.text
    assert await _notification_kinds(isolated_sessionmaker, UUID(str(author["id"]))) == []

    other_author, other_author_headers = await register_user(client)
    event = await create_event(client, other_author_headers, sport_type_id)
    recipient, recipient_headers = await register_user(client)
    recipient_join = await client.post(
        f"/api/v2/events/{event['id']}/participants",
        headers=recipient_headers,
    )
    assert recipient_join.status_code == 201, recipient_join.text
    author_inbox = await client.get(
        "/api/v2/notifications",
        headers=other_author_headers,
    )
    assert author_inbox.status_code == 200, author_inbox.text
    assert [item["kind"] for item in author_inbox.json()["items"]] == ["PARTICIPANT_JOINED"]
    await _set_user_active(
        isolated_sessionmaker,
        UUID(str(recipient["id"])),
        active=False,
    )
    updated = await client.patch(
        f"/api/v2/events/{event['id']}",
        headers=other_author_headers,
        json={"name": f"{event['name']} updated"},
    )
    assert updated.status_code == 200, updated.text
    assert await _notification_kinds(isolated_sessionmaker, UUID(str(recipient["id"]))) == []


async def test_reminders_window_payload_and_reschedule(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    isolated_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    sport_type_id = await get_sport_type_id(client)
    now = now_utc()
    inside = await create_event(
        client,
        auth_headers,
        sport_type_id,
        starts_at=iso(now + timedelta(hours=2)),
        ends_at=iso(now + timedelta(hours=3)),
    )
    outside = await create_event(
        client,
        auth_headers,
        sport_type_id,
        starts_at=iso(now + timedelta(hours=25)),
        ends_at=iso(now + timedelta(hours=26)),
    )
    _participant, participant_headers = await register_user(client)
    for event in (inside, outside):
        joined = await client.post(
            f"/api/v2/events/{event['id']}/participants",
            headers=participant_headers,
        )
        assert joined.status_code == 201, joined.text

    assert await _run_reminders(isolated_sessionmaker) == 1
    inbox = await client.get("/api/v2/notifications", headers=participant_headers)
    assert inbox.status_code == 200, inbox.text
    reminders = [item for item in inbox.json()["items"] if item["kind"] == "EVENT_REMINDER"]
    assert len(reminders) == 1
    assert reminders[0]["event_id"] == inside["id"]
    assert parse_iso(reminders[0]["payload"]["starts_at"]) == parse_iso(inside["starts_at"])
    assert await _run_reminders(isolated_sessionmaker) == 0

    moved_start = now + timedelta(hours=4)
    moved_end = now + timedelta(hours=5)
    rescheduled = await client.patch(
        f"/api/v2/events/{inside['id']}",
        headers=auth_headers,
        json={"starts_at": iso(moved_start), "ends_at": iso(moved_end)},
    )
    assert rescheduled.status_code == 200, rescheduled.text

    assert await _run_reminders(isolated_sessionmaker) == 1
    assert await _run_reminders(isolated_sessionmaker) == 0
    after_reschedule = await client.get(
        "/api/v2/notifications",
        headers=participant_headers,
    )
    assert after_reschedule.status_code == 200, after_reschedule.text
    reminder_items = [
        item for item in after_reschedule.json()["items"] if item["kind"] == "EVENT_REMINDER"
    ]
    assert len(reminder_items) == 2
    assert all(item["event_id"] == inside["id"] for item in reminder_items)
    starts = sorted(parse_iso(item["payload"]["starts_at"]) for item in reminder_items)
    assert starts == sorted(
        [
            parse_iso(inside["starts_at"]),
            parse_iso(rescheduled.json()["starts_at"]),
        ]
    )


async def test_reminders_skip_inactive_and_left_participants(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    isolated_sessionmaker: async_sessionmaker[AsyncSession],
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
    _active, active_headers = await register_user(client)
    inactive, inactive_headers = await register_user(client)
    _left, left_headers = await register_user(client)
    for headers in (active_headers, inactive_headers, left_headers):
        joined = await client.post(
            f"/api/v2/events/{event['id']}/participants",
            headers=headers,
        )
        assert joined.status_code == 201, joined.text
    left_event = await client.delete(
        f"/api/v2/events/{event['id']}/participants/me",
        headers=left_headers,
    )
    assert left_event.status_code == 200, left_event.text
    await _set_user_active(
        isolated_sessionmaker,
        UUID(str(inactive["id"])),
        active=False,
    )

    assert await _run_reminders(isolated_sessionmaker) == 1

    active_inbox = await client.get(
        "/api/v2/notifications",
        headers=active_headers,
    )
    assert active_inbox.status_code == 200, active_inbox.text
    assert [
        item["kind"] for item in active_inbox.json()["items"] if item["kind"] == "EVENT_REMINDER"
    ] == ["EVENT_REMINDER"]
    left_inbox = await client.get("/api/v2/notifications", headers=left_headers)
    assert left_inbox.status_code == 200, left_inbox.text
    assert all(item["kind"] != "EVENT_REMINDER" for item in left_inbox.json()["items"])
    assert (
        await _notification_kinds(
            isolated_sessionmaker,
            UUID(str(inactive["id"])),
        )
        == []
    )


async def test_mark_read_is_idempotent(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
) -> None:
    sport_type_id = await get_sport_type_id(client)
    event = await create_event(client, auth_headers, sport_type_id)
    for _ in range(2):
        _participant, participant_headers = await register_user(client)
        joined = await client.post(
            f"/api/v2/events/{event['id']}/participants",
            headers=participant_headers,
        )
        assert joined.status_code == 201, joined.text

    inbox = await client.get("/api/v2/notifications", headers=auth_headers)
    assert inbox.status_code == 200, inbox.text
    items = inbox.json()["items"]
    assert len(items) == 2
    notification_id = items[0]["id"]

    first = await client.patch(
        f"/api/v2/notifications/{notification_id}/read",
        headers=auth_headers,
    )
    assert first.status_code == 200, first.text
    assert first.json()["read_at"] is not None
    second = await client.patch(
        f"/api/v2/notifications/{notification_id}/read",
        headers=auth_headers,
    )
    assert second.status_code == 200, second.text
    assert second.json()["read_at"] == first.json()["read_at"]
    assert second.json()["id"] == first.json()["id"]

    count = await client.get("/api/v2/notifications/unread-count", headers=auth_headers)
    assert count.status_code == 200, count.text
    assert count.json()["unread_count"] == 1
    read_all = await client.post("/api/v2/notifications/read-all", headers=auth_headers)
    assert read_all.status_code == 200, read_all.text
    assert read_all.json()["updated"] == 1
    read_all_again = await client.post(
        "/api/v2/notifications/read-all",
        headers=auth_headers,
    )
    assert read_all_again.status_code == 200, read_all_again.text
    assert read_all_again.json()["updated"] == 0


async def test_deleting_user_cascades_notifications(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    isolated_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    sport_type_id = await get_sport_type_id(client)
    event = await create_event(client, auth_headers, sport_type_id)
    recipient, recipient_headers = await register_user(client)
    joined = await client.post(
        f"/api/v2/events/{event['id']}/participants",
        headers=recipient_headers,
    )
    assert joined.status_code == 201, joined.text
    updated = await client.patch(
        f"/api/v2/events/{event['id']}",
        headers=auth_headers,
        json={"name": f"{event['name']} updated"},
    )
    assert updated.status_code == 200, updated.text

    recipient_id = UUID(str(recipient["id"]))
    author_id = UUID(str(registered_user["id"]))
    assert await _notification_kinds(isolated_sessionmaker, recipient_id) == ["EVENT_UPDATED"]
    assert await _notification_kinds(isolated_sessionmaker, author_id) == ["PARTICIPANT_JOINED"]

    await _delete_user(isolated_sessionmaker, recipient_id)

    assert await _notification_kinds(isolated_sessionmaker, recipient_id) == []
    assert await _notification_kinds(isolated_sessionmaker, author_id) == ["PARTICIPANT_JOINED"]


async def test_reminder_window_exact_boundaries(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    isolated_sessionmaker: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """INV-F-09: окно напоминания — `now < starts_at <= now + 24h`."""
    sport_type_id = await get_sport_type_id(client)
    frozen_now = now_utc() + timedelta(days=10)

    before = await create_event(
        client,
        auth_headers,
        sport_type_id,
        starts_at=iso(frozen_now),
        ends_at=iso(frozen_now + timedelta(hours=1)),
    )
    inside = await create_event(
        client,
        auth_headers,
        sport_type_id,
        starts_at=iso(frozen_now + timedelta(hours=24) - timedelta(seconds=1)),
        ends_at=iso(frozen_now + timedelta(hours=25)),
    )
    boundary = await create_event(
        client,
        auth_headers,
        sport_type_id,
        starts_at=iso(frozen_now + timedelta(hours=24)),
        ends_at=iso(frozen_now + timedelta(hours=25)),
    )
    after = await create_event(
        client,
        auth_headers,
        sport_type_id,
        starts_at=iso(frozen_now + timedelta(hours=24) + timedelta(seconds=1)),
        ends_at=iso(frozen_now + timedelta(hours=25)),
    )
    ongoing = await create_event(
        client,
        auth_headers,
        sport_type_id,
        starts_at=iso(frozen_now - timedelta(hours=1)),
        ends_at=iso(frozen_now + timedelta(hours=1)),
    )
    _participant, participant_headers = await register_user(client)
    for event in (before, inside, boundary, after, ongoing):
        joined = await client.post(
            f"/api/v2/events/{event['id']}/participants",
            headers=participant_headers,
        )
        assert joined.status_code == 201, joined.text

    monkeypatch.setattr(
        notification_use_cases_module,
        "now_utc",
        lambda: frozen_now,
    )
    assert await _run_reminders(isolated_sessionmaker) == 2
    assert await _run_reminders(isolated_sessionmaker) == 0

    inbox = await client.get("/api/v2/notifications", headers=participant_headers)
    assert inbox.status_code == 200, inbox.text
    reminders = [item for item in inbox.json()["items"] if item["kind"] == "EVENT_REMINDER"]
    assert {item["event_id"] for item in reminders} == {
        inside["id"],
        boundary["id"],
    }
    payload_starts = {item["event_id"]: item["payload"]["starts_at"] for item in reminders}
    assert parse_iso(payload_starts[inside["id"]]) == parse_iso(inside["starts_at"])
    assert parse_iso(payload_starts[boundary["id"]]) == parse_iso(boundary["starts_at"])


async def test_deleting_event_keeps_notification_with_null_event_id(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    isolated_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """INV-F-14: удаление события обнуляет `event_id` и сохраняет уведомление."""
    sport_type_id = await get_sport_type_id(client)
    event = await create_event(client, auth_headers, sport_type_id)
    _participant, participant_headers = await register_user(client)
    joined = await client.post(
        f"/api/v2/events/{event['id']}/participants",
        headers=participant_headers,
    )
    assert joined.status_code == 201, joined.text

    author_id = UUID(str(registered_user["id"]))
    assert await _notification_kinds(isolated_sessionmaker, author_id) == ["PARTICIPANT_JOINED"]
    deleted = await client.delete(f"/api/v2/events/{event['id']}", headers=auth_headers)
    assert deleted.status_code == 200, deleted.text

    inbox = await client.get("/api/v2/notifications", headers=auth_headers)
    assert inbox.status_code == 200, inbox.text
    items = inbox.json()["items"]
    assert len(items) == 1
    assert items[0]["kind"] == "PARTICIPANT_JOINED"
    assert items[0]["event_id"] is None
    assert items[0]["payload"]["participant_user_id"] is not None

    async with isolated_sessionmaker() as session:
        result = await session.execute(
            select(NotificationORM.event_id).where(NotificationORM.user_id == author_id)
        )
        assert list(result.scalars().all()) == [None]


async def test_join_rolls_back_when_notification_fails(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    isolated_sessionmaker: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """INV-F-12: отклик и уведомление — одна транзакция."""
    sport_type_id = await get_sport_type_id(client)
    event = await create_event(client, auth_headers, sport_type_id)
    _participant, participant_headers = await register_user(client)

    async def failing_add(
        self: SqlNotificationRepository,
        notification: object,
    ) -> bool:
        raise InfraError(details={"notification": "forced_failure"})

    monkeypatch.setattr(SqlNotificationRepository, "add", failing_add)
    failed = await client.post(
        f"/api/v2/events/{event['id']}/participants",
        headers=participant_headers,
    )
    assert failed.status_code == 500
    assert failed.json()["error_code"] == "INFRA_ERROR"

    participants = await client.get(
        f"/api/v2/events/{event['id']}/participants",
        headers=auth_headers,
    )
    assert participants.status_code == 200, participants.text
    assert participants.json()["items"] == []
    async with isolated_sessionmaker() as session:
        result = await session.execute(
            select(EventParticipantORM.id).where(
                EventParticipantORM.event_id == UUID(str(event["id"]))
            )
        )
        assert list(result.scalars().all()) == []
    author_inbox = await client.get("/api/v2/notifications", headers=auth_headers)
    assert author_inbox.status_code == 200, author_inbox.text
    assert author_inbox.json()["items"] == []

    monkeypatch.undo()
    joined = await client.post(
        f"/api/v2/events/{event['id']}/participants",
        headers=participant_headers,
    )
    assert joined.status_code == 201, joined.text
    after = await client.get("/api/v2/notifications", headers=auth_headers)
    assert after.status_code == 200, after.text
    assert [item["kind"] for item in after.json()["items"]] == ["PARTICIPANT_JOINED"]


async def test_event_update_rolls_back_when_notification_fails(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """INV-F-12: изменение события и уведомления — одна транзакция."""
    sport_type_id = await get_sport_type_id(client)
    event = await create_event(client, auth_headers, sport_type_id)
    _participant, participant_headers = await register_user(client)
    joined = await client.post(
        f"/api/v2/events/{event['id']}/participants",
        headers=participant_headers,
    )
    assert joined.status_code == 201, joined.text

    async def failing_add(
        self: SqlNotificationRepository,
        notification: object,
    ) -> bool:
        raise InfraError(details={"notification": "forced_failure"})

    monkeypatch.setattr(SqlNotificationRepository, "add", failing_add)
    failed = await client.patch(
        f"/api/v2/events/{event['id']}",
        headers=auth_headers,
        json={"name": f"{event['name']} не должно сохраниться"},
    )
    assert failed.status_code == 500
    assert failed.json()["error_code"] == "INFRA_ERROR"

    unchanged = await client.get(f"/api/v2/events/{event['id']}")
    assert unchanged.status_code == 200, unchanged.text
    assert unchanged.json()["name"] == event["name"]
    participant_inbox = await client.get(
        "/api/v2/notifications",
        headers=participant_headers,
    )
    assert participant_inbox.status_code == 200, participant_inbox.text
    assert participant_inbox.json()["items"] == []

    monkeypatch.undo()
    updated = await client.patch(
        f"/api/v2/events/{event['id']}",
        headers=auth_headers,
        json={"name": f"{event['name']} сохранено"},
    )
    assert updated.status_code == 200, updated.text
    after = await client.get("/api/v2/notifications", headers=participant_headers)
    assert after.status_code == 200, after.text
    assert [item["kind"] for item in after.json()["items"]] == ["EVENT_UPDATED"]


class RecordingLogger:
    def __init__(self) -> None:
        self.entries: list[tuple[str, dict[str, object]]] = []

    def info(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def warning(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def error(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))


async def test_notification_use_cases_log_enter_exit_without_pii(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    isolated_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """AC-18/INV-F-21: entering/completed без payload, email и текста события."""
    sport_type_id = await get_sport_type_id(client)
    secret_name = f"Секретное событие {uuid4().hex}"
    secret_description = f"Секретное описание {uuid4().hex}"
    now = now_utc()
    event = await create_event(
        client,
        auth_headers,
        sport_type_id,
        name=secret_name,
        description=secret_description,
        starts_at=iso(now + timedelta(hours=2)),
        ends_at=iso(now + timedelta(hours=3)),
    )
    participant, participant_headers = await register_user(client)
    joined = await client.post(
        f"/api/v2/events/{event['id']}/participants",
        headers=participant_headers,
    )
    assert joined.status_code == 201, joined.text
    updated = await client.patch(
        f"/api/v2/events/{event['id']}",
        headers=auth_headers,
        json={"name": f"{secret_name} обновлённое"},
    )
    assert updated.status_code == 200, updated.text

    recorder = RecordingLogger()
    author_id = UUID(str(registered_user["id"]))
    async with isolated_sessionmaker() as session:
        notifications = SqlNotificationRepository(session)
        uow = SqlAlchemyUnitOfWork(session)
        tracer = get_tracer()
        page = await ListNotificationsUseCase(
            notifications,
            recorder,
            tracer,
        ).execute(author_id, unread_only=False, cursor=None, limit=20)
        await GetUnreadNotificationCountUseCase(
            notifications,
            recorder,
            tracer,
        ).execute(author_id)
        await MarkNotificationReadUseCase(
            notifications,
            uow,
            recorder,
            tracer,
        ).execute(author_id, page.items[0].id)
        await MarkAllNotificationsReadUseCase(
            notifications,
            uow,
            recorder,
            tracer,
        ).execute(author_id)
        await SendEventRemindersUseCase(
            notifications,
            uow,
            recorder,
            tracer,
        ).execute()

    event_names = [name for name, _ in recorder.entries]
    expected_entering = (
        "list_notifications.entering",
        "get_unread_notifications.entering",
        "mark_notification_read.entering",
        "mark_all_notifications_read.entering",
        "send_event_reminders.entering",
    )
    for entering in expected_entering:
        completed = entering.replace(".entering", ".completed")
        assert entering in event_names
        assert completed in event_names
        assert event_names.index(entering) < event_names.index(completed)

    forbidden_keys = {
        "payload",
        "email",
        "notes",
        "description",
        "name",
        "starts_at",
        "username",
    }
    forbidden_values = {
        secret_name,
        secret_description,
        str(registered_user["email"]),
        str(registered_user["username"]),
        str(participant["email"]),
        str(participant["username"]),
    }
    for _, fields in recorder.entries:
        assert not forbidden_keys & fields.keys()
        rendered = str(fields)
        assert all(secret not in rendered for secret in forbidden_values)
