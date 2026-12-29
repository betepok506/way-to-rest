# FEAT-001: роутер событий и участников. Бизнес-логика — в use cases.

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.application.dtos import (
    CreateEventCommand,
    EventDTO,
    EventFilters,
    EventParticipantDTO,
    EventParticipantPageDTO,
    ListEventsQuery,
    ParticipationDTO,
    UpdateEventCommand,
)
from app.presentation.api.dependencies import (
    CreateEventUseCaseDep,
    DeleteEventUseCaseDep,
    GetEventUseCaseDep,
    JoinEventUseCaseDep,
    LeaveEventUseCaseDep,
    ListEventParticipantsUseCaseDep,
    ListEventsUseCaseDep,
    PrincipalDep,
    UpdateEventUseCaseDep,
)
from app.presentation.schemas.events import (
    CreateEventRequest,
    EventListParams,
    EventPageResponse,
    EventParticipantPageResponse,
    EventParticipantResponse,
    EventResponse,
    PageParams,
    ParticipationResponse,
    UpdateEventRequest,
)
from app.presentation.schemas.user import MessageResponse

router = APIRouter(prefix="/api/v2/events", tags=["events"])


def _event_response(event: EventDTO) -> EventResponse:
    return EventResponse(
        id=event.id,
        author_id=event.author_id,
        author_username=event.author_username,
        name=event.name,
        description=event.description,
        sport_type_id=event.sport_type_id,
        sport_type_code=event.sport_type_code,
        sport_type_name=event.sport_type_name,
        access_type=event.access_type,
        starts_at=event.starts_at,
        ends_at=event.ends_at,
        time_zone=event.time_zone,
        place_name=event.place_name,
        address=event.address,
        latitude=event.latitude,
        longitude=event.longitude,
        equipment=event.equipment,
        restrictions=event.restrictions,
        max_participants=event.max_participants,
        participants_count=event.participants_count,
        distance_km=event.distance_km,
        created_at=event.created_at,
        updated_at=event.updated_at,
        community_id=event.community_id,
        community_name=event.community_name,
    )


def _participation_response(participation: ParticipationDTO) -> ParticipationResponse:
    return ParticipationResponse(
        event_id=participation.event_id,
        user_id=participation.user_id,
        status=participation.status,
        participants_count=participation.participants_count,
        created_at=participation.created_at,
        updated_at=participation.updated_at,
    )


def _participant_response(participant: EventParticipantDTO) -> EventParticipantResponse:
    return EventParticipantResponse(
        user_id=participant.user_id,
        username=participant.username,
        # list_active_participants возвращает только статус GOING (FEAT-001).
        status="GOING",
        created_at=participant.created_at,
    )


def _create_command(body: CreateEventRequest) -> CreateEventCommand:
    return CreateEventCommand(
        name=body.name,
        description=body.description,
        sport_type_id=body.sport_type_id,
        access_type=body.access_type,
        starts_at=body.starts_at,
        ends_at=body.ends_at,
        time_zone=body.time_zone,
        place_name=body.place_name,
        address=body.address,
        latitude=body.latitude,
        longitude=body.longitude,
        equipment=body.equipment,
        restrictions=body.restrictions,
        max_participants=body.max_participants,
        community_id=body.community_id,
    )


@router.post(
    "",
    response_model=EventResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Создать событие",
)
async def create_event(
    body: CreateEventRequest,
    principal: PrincipalDep,
    use_case: CreateEventUseCaseDep,
) -> EventResponse:
    event = await use_case.execute(principal.user_id, _create_command(body))
    return _event_response(event)


@router.get(
    "",
    response_model=EventPageResponse,
    summary="Поиск и фильтрация событий",
)
async def list_events(
    params: Annotated[EventListParams, Query()],
    use_case: ListEventsUseCaseDep,
) -> EventPageResponse:
    page = await use_case.execute(
        ListEventsQuery(
            filters=EventFilters(
                q=params.q,
                sport_type_id=params.sport_type_id,
                access_type=params.access_type,
                author_id=params.author_id,
                time_from=params.time_from,
                time_to=params.time_to,
                latitude=params.latitude,
                longitude=params.longitude,
                radius_km=params.radius_km,
                min_latitude=params.min_latitude,
                min_longitude=params.min_longitude,
                max_latitude=params.max_latitude,
                max_longitude=params.max_longitude,
                community_id=params.community_id,
            ),
            cursor=params.cursor,
            limit=params.limit,
            sort=params.sort,
            order=params.order,
        )
    )
    return EventPageResponse(
        items=[_event_response(item) for item in page.items],
        next_cursor=page.next_cursor,
        has_more=page.has_more,
    )


@router.get(
    "/{event_id}",
    response_model=EventResponse,
    summary="Получить событие",
)
async def get_event(event_id: UUID, use_case: GetEventUseCaseDep) -> EventResponse:
    return _event_response(await use_case.execute(event_id))


@router.patch(
    "/{event_id}",
    response_model=EventResponse,
    summary="Изменить событие (только автор)",
)
async def update_event(
    event_id: UUID,
    body: UpdateEventRequest,
    principal: PrincipalDep,
    use_case: UpdateEventUseCaseDep,
) -> EventResponse:
    event = await use_case.execute(
        principal.user_id,
        event_id,
        UpdateEventCommand(
            name=body.name,
            description=body.description,
            sport_type_id=body.sport_type_id,
            access_type=body.access_type,
            starts_at=body.starts_at,
            ends_at=body.ends_at,
            time_zone=body.time_zone,
            place_name=body.place_name,
            address=body.address,
            latitude=body.latitude,
            longitude=body.longitude,
            equipment=body.equipment,
            restrictions=body.restrictions,
            max_participants=body.max_participants,
            fields_set=frozenset(body.model_fields_set),
        ),
    )
    return _event_response(event)


@router.delete(
    "/{event_id}",
    response_model=MessageResponse,
    summary="Удалить событие (только автор)",
)
async def delete_event(
    event_id: UUID,
    principal: PrincipalDep,
    use_case: DeleteEventUseCaseDep,
) -> MessageResponse:
    await use_case.execute(principal.user_id, event_id)
    return MessageResponse(message="Событие удалено")


@router.post(
    "/{event_id}/participants",
    response_model=ParticipationResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        status.HTTP_200_OK: {
            "model": ParticipationResponse,
            "description": "Повторный или возобновлённый отклик",
        }
    },
    summary="Откликнуться на событие",
)
async def join_event(
    event_id: UUID,
    response: Response,
    principal: PrincipalDep,
    use_case: JoinEventUseCaseDep,
) -> ParticipationResponse:
    result = await use_case.execute(principal.user_id, event_id)
    if not result.created:
        response.status_code = status.HTTP_200_OK
    return _participation_response(result.participation)


@router.delete(
    "/{event_id}/participants/me",
    response_model=ParticipationResponse,
    summary="Отменить отклик",
)
async def leave_event(
    event_id: UUID,
    principal: PrincipalDep,
    use_case: LeaveEventUseCaseDep,
) -> ParticipationResponse:
    participation = await use_case.execute(principal.user_id, event_id)
    return _participation_response(participation)


@router.get(
    "/{event_id}/participants",
    response_model=EventParticipantPageResponse,
    summary="Список активных участников события",
)
async def list_event_participants(
    event_id: UUID,
    params: Annotated[PageParams, Query()],
    _: PrincipalDep,
    use_case: ListEventParticipantsUseCaseDep,
) -> EventParticipantPageResponse:
    page = await use_case.execute(
        event_id,
        cursor=params.cursor,
        limit=params.limit,
    )
    return _event_page_response(page)


def _event_page_response(page: EventParticipantPageDTO) -> EventParticipantPageResponse:
    return EventParticipantPageResponse(
        items=[_participant_response(item) for item in page.items],
        next_cursor=page.next_cursor,
        has_more=page.has_more,
    )
