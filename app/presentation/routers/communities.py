# Роутер групп, сообществ и федераций.

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.application.dtos import (
    CommunityDTO,
    CommunityFilters,
    CommunityMemberDTO,
    CommunityMemberPageDTO,
    CommunityPageDTO,
    CreateCommunityCommand,
    UpdateCommunityCommand,
)
from app.presentation.api.dependencies import (
    CreateCommunityUseCaseDep,
    DeleteCommunityUseCaseDep,
    GetCommunityUseCaseDep,
    JoinCommunityUseCaseDep,
    LeaveCommunityUseCaseDep,
    ListCommunitiesUseCaseDep,
    ListCommunityMembersUseCaseDep,
    PrincipalDep,
    RemoveCommunityMemberUseCaseDep,
    TransferCommunityOwnershipUseCaseDep,
    UpdateCommunityMemberRoleUseCaseDep,
    UpdateCommunityUseCaseDep,
)
from app.presentation.schemas.communities import (
    CommunityListParams,
    CommunityMemberPageResponse,
    CommunityMemberResponse,
    CommunityMemberRoleRequest,
    CommunityOwnershipRequest,
    CommunityPageResponse,
    CommunityResponse,
    CreateCommunityRequest,
    UpdateCommunityRequest,
)
from app.presentation.schemas.events import PageParams
from app.presentation.schemas.user import MessageResponse

router = APIRouter(prefix="/api/v2/communities", tags=["communities"])


def _community_response(community: CommunityDTO) -> CommunityResponse:
    return CommunityResponse(
        id=community.id,
        name=community.name,
        description=community.description,
        kind=community.kind,
        owner_id=community.owner_id,
        owner_username=community.owner_username,
        country=community.country,
        region=community.region,
        republic=community.republic,
        city=community.city,
        members_count=community.members_count,
        created_at=community.created_at,
        updated_at=community.updated_at,
    )


def _community_member_response(member: CommunityMemberDTO) -> CommunityMemberResponse:
    return CommunityMemberResponse(
        user_id=member.user_id,
        username=member.username,
        role=member.role,
        created_at=member.created_at,
    )


def _community_page_response(page: CommunityPageDTO) -> CommunityPageResponse:
    return CommunityPageResponse(
        items=[_community_response(item) for item in page.items],
        next_cursor=page.next_cursor,
        has_more=page.has_more,
    )


def _member_page_response(page: CommunityMemberPageDTO) -> CommunityMemberPageResponse:
    return CommunityMemberPageResponse(
        items=[_community_member_response(item) for item in page.items],
        next_cursor=page.next_cursor,
        has_more=page.has_more,
    )


@router.post(
    "",
    response_model=CommunityResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Создать сообщество, группу или федерацию",
)
async def create_community(
    body: CreateCommunityRequest,
    principal: PrincipalDep,
    use_case: CreateCommunityUseCaseDep,
) -> CommunityResponse:
    community = await use_case.execute(
        principal.user_id,
        CreateCommunityCommand(
            name=body.name,
            description=body.description,
            kind=body.kind,
            country=body.country,
            region=body.region,
            republic=body.republic,
            city=body.city,
        ),
    )
    return _community_response(community)


@router.get(
    "",
    response_model=CommunityPageResponse,
    summary="Список и поиск сообществ",
)
async def list_communities(
    params: Annotated[CommunityListParams, Query()],
    use_case: ListCommunitiesUseCaseDep,
) -> CommunityPageResponse:
    page = await use_case.execute(
        CommunityFilters(
            q=params.q,
            kind=params.kind,
            city=params.city,
            region=params.region,
        ),
        cursor=params.cursor,
        limit=params.limit,
    )
    return _community_page_response(page)


@router.get(
    "/{community_id}",
    response_model=CommunityResponse,
    summary="Получить сообщество",
)
async def get_community(
    community_id: UUID,
    use_case: GetCommunityUseCaseDep,
) -> CommunityResponse:
    return _community_response(await use_case.execute(community_id))


@router.patch(
    "/{community_id}",
    response_model=CommunityResponse,
    summary="Изменить сообщество",
)
async def update_community(
    community_id: UUID,
    body: UpdateCommunityRequest,
    principal: PrincipalDep,
    use_case: UpdateCommunityUseCaseDep,
) -> CommunityResponse:
    community = await use_case.execute(
        principal.user_id,
        community_id,
        UpdateCommunityCommand(
            name=body.name,
            description=body.description,
            country=body.country,
            region=body.region,
            republic=body.republic,
            city=body.city,
            fields_set=frozenset(body.model_fields_set),
        ),
    )
    return _community_response(community)


@router.delete(
    "/{community_id}",
    response_model=MessageResponse,
    summary="Удалить сообщество",
)
async def delete_community(
    community_id: UUID,
    principal: PrincipalDep,
    use_case: DeleteCommunityUseCaseDep,
) -> MessageResponse:
    await use_case.execute(principal.user_id, community_id)
    return MessageResponse(message="Сообщество удалено")


@router.get(
    "/{community_id}/members",
    response_model=CommunityMemberPageResponse,
    summary="Список участников сообщества",
)
async def list_community_members(
    community_id: UUID,
    params: Annotated[PageParams, Query()],
    use_case: ListCommunityMembersUseCaseDep,
) -> CommunityMemberPageResponse:
    page = await use_case.execute(
        community_id,
        cursor=params.cursor,
        limit=params.limit,
    )
    return _member_page_response(page)


@router.post(
    "/{community_id}/members",
    response_model=CommunityMemberResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        status.HTTP_200_OK: {
            "model": CommunityMemberResponse,
            "description": "Участник уже состоит в сообществе",
        }
    },
    summary="Вступить в сообщество",
)
async def join_community(
    community_id: UUID,
    response: Response,
    principal: PrincipalDep,
    use_case: JoinCommunityUseCaseDep,
) -> CommunityMemberResponse:
    result = await use_case.execute(principal.user_id, community_id)
    if not result.created:
        response.status_code = status.HTTP_200_OK
    return _community_member_response(result.member)


@router.delete(
    "/{community_id}/members/me",
    response_model=MessageResponse,
    summary="Покинуть сообщество",
)
async def leave_community(
    community_id: UUID,
    principal: PrincipalDep,
    use_case: LeaveCommunityUseCaseDep,
) -> MessageResponse:
    await use_case.execute(principal.user_id, community_id)
    return MessageResponse(message="Участие в сообществе отменено")


@router.patch(
    "/{community_id}/members/{user_id}",
    response_model=CommunityMemberResponse,
    summary="Назначить или снять администратора",
)
async def update_community_member_role(
    community_id: UUID,
    user_id: UUID,
    body: CommunityMemberRoleRequest,
    principal: PrincipalDep,
    use_case: UpdateCommunityMemberRoleUseCaseDep,
) -> CommunityMemberResponse:
    member = await use_case.execute(
        principal.user_id,
        community_id,
        user_id,
        body.role,
    )
    return _community_member_response(member)


@router.delete(
    "/{community_id}/members/{user_id}",
    response_model=MessageResponse,
    summary="Удалить участника сообщества",
)
async def remove_community_member(
    community_id: UUID,
    user_id: UUID,
    principal: PrincipalDep,
    use_case: RemoveCommunityMemberUseCaseDep,
) -> MessageResponse:
    await use_case.execute(principal.user_id, community_id, user_id)
    return MessageResponse(message="Участник удалён из сообщества")


@router.post(
    "/{community_id}/ownership",
    response_model=CommunityResponse,
    summary="Передать владение сообществом",
)
async def transfer_community_ownership(
    community_id: UUID,
    body: CommunityOwnershipRequest,
    principal: PrincipalDep,
    use_case: TransferCommunityOwnershipUseCaseDep,
) -> CommunityResponse:
    community = await use_case.execute(
        principal.user_id,
        community_id,
        body.new_owner_id,
    )
    return _community_response(community)
