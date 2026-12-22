# Use cases групп, сообществ и федераций.

from dataclasses import asdict, replace
from uuid import UUID, uuid4

from app.application.dtos import (
    CommunityDTO,
    CommunityFilters,
    CommunityMemberDTO,
    CommunityMemberPageDTO,
    CommunityPageDTO,
    CreateCommunityCommand,
    JoinCommunityResult,
    UpdateCommunityCommand,
)
from app.application.fingerprint import filters_fingerprint
from app.application.observability import Logger, Tracer
from app.application.pagination import (
    decode_community_cursor,
    decode_community_member_cursor,
    encode_community_cursor,
    encode_community_member_cursor,
)
from app.application.ports import CommunityRepository, UnitOfWork, UserRepository
from app.application.use_cases.common import (
    sanitize_optional,
    sanitize_required,
    validate_limit,
    validation_error,
)
from app.core.exceptions import DomainError, InfraError
from app.core.time import now_utc
from app.domain.entities import (
    Community,
    CommunityMember,
    CommunityRole,
)


def _details_or_error(details: CommunityDTO | None) -> CommunityDTO:
    if details is None:
        raise InfraError(details={"community": "missing_after_write"})
    return details


async def _require_member(
    communities: CommunityRepository,
    community_id: UUID,
    user_id: UUID,
) -> CommunityMember:
    member = await communities.get_member(community_id, user_id)
    if member is None:
        raise DomainError("FORBIDDEN", "Требуется участие в сообществе", 403)
    return member


async def _require_role(
    communities: CommunityRepository,
    community_id: UUID,
    user_id: UUID,
    allowed: set[CommunityRole],
) -> CommunityMember:
    member = await _require_member(communities, community_id, user_id)
    if member.role not in allowed:
        raise DomainError("FORBIDDEN", "Недостаточно прав", 403)
    return member


class CreateCommunityUseCase:
    def __init__(
        self,
        communities: CommunityRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._communities = communities
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(self, user_id: UUID, cmd: CreateCommunityCommand) -> CommunityDTO:
        self._logger.info(
            "create_community.entering",
            user_id=str(user_id),
            kind=cmd.kind.value,
        )
        with self._tracer.start_as_current_span("use_case.create_community"):
            async with self._uow.transaction():
                now = now_utc()
                community = Community(
                    id=uuid4(),
                    name=sanitize_required(cmd.name, "name", 150),
                    description=sanitize_optional(cmd.description, 2000),
                    kind=cmd.kind,
                    owner_id=user_id,
                    country=sanitize_optional(cmd.country, 100),
                    region=sanitize_optional(cmd.region, 100),
                    republic=sanitize_optional(cmd.republic, 100),
                    city=sanitize_optional(cmd.city, 100),
                    created_at=now,
                    updated_at=now,
                )
                owner_member = CommunityMember(
                    id=uuid4(),
                    community_id=community.id,
                    user_id=user_id,
                    role=CommunityRole.OWNER,
                    created_at=now,
                    updated_at=now,
                )
                await self._communities.add(community, owner_member)
                result = _details_or_error(await self._communities.get_details(community.id))
        self._logger.info(
            "create_community.completed",
            user_id=str(user_id),
            community_id=str(result.id),
        )
        return result


class GetCommunityUseCase:
    def __init__(
        self,
        communities: CommunityRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._communities = communities
        self._logger = logger
        self._tracer = tracer

    async def execute(self, community_id: UUID) -> CommunityDTO:
        self._logger.info(
            "get_community.entering",
            community_id=str(community_id),
        )
        with self._tracer.start_as_current_span("use_case.get_community"):
            community = await self._communities.get_details(community_id)
        if community is None:
            raise DomainError("COMMUNITY_NOT_FOUND", "Сообщество не найдено", 404)
        self._logger.info(
            "get_community.completed",
            community_id=str(community_id),
        )
        return community


class ListCommunitiesUseCase:
    def __init__(
        self,
        communities: CommunityRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._communities = communities
        self._logger = logger
        self._tracer = tracer

    async def execute(
        self,
        filters: CommunityFilters,
        *,
        cursor: str | None,
        limit: int,
    ) -> CommunityPageDTO:
        self._logger.info(
            "list_communities.entering",
            limit=limit,
            has_query=filters.q is not None,
        )
        with self._tracer.start_as_current_span("use_case.list_communities"):
            validate_limit(limit)
            normalized_filters = replace(
                filters,
                q=sanitize_optional(filters.q, 100),
                city=sanitize_optional(filters.city, 100),
                region=sanitize_optional(filters.region, 100),
            )
            filters_hash = filters_fingerprint(asdict(normalized_filters))
            after = decode_community_cursor(cursor) if cursor is not None else None
            if after is not None and after.filters_hash != filters_hash:
                raise DomainError("INVALID_CURSOR", "Неверный курсор", 400)
            rows = await self._communities.list_communities(
                normalized_filters,
                after=after,
                limit=limit + 1,
            )
            has_more = len(rows) > limit
            items = rows[:limit]
            next_cursor = (
                encode_community_cursor(
                    items[-1].name,
                    items[-1].id,
                    filters_hash,
                )
                if has_more and items
                else None
            )
            result = CommunityPageDTO(
                items=items,
                next_cursor=next_cursor,
                has_more=has_more,
            )
        self._logger.info(
            "list_communities.completed",
            result_count=len(result.items),
            has_more=result.has_more,
        )
        return result


class UpdateCommunityUseCase:
    def __init__(
        self,
        communities: CommunityRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._communities = communities
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(
        self,
        user_id: UUID,
        community_id: UUID,
        cmd: UpdateCommunityCommand,
    ) -> CommunityDTO:
        self._logger.info(
            "update_community.entering",
            user_id=str(user_id),
            community_id=str(community_id),
            changed_fields=sorted(cmd.fields_set),
        )
        with self._tracer.start_as_current_span("use_case.update_community"):
            async with self._uow.transaction():
                community = await self._communities.get_for_update(community_id)
                if community is None:
                    raise DomainError("COMMUNITY_NOT_FOUND", "Сообщество не найдено", 404)
                await _require_role(
                    self._communities,
                    community_id,
                    user_id,
                    {CommunityRole.OWNER, CommunityRole.ADMIN},
                )
                if not cmd.fields_set:
                    result = _details_or_error(await self._communities.get_details(community_id))
                else:
                    name = community.name
                    if "name" in cmd.fields_set:
                        if cmd.name is None:
                            raise validation_error("name", "Поле обязательно")
                        name = sanitize_required(cmd.name, "name", 150)
                    description = community.description
                    if "description" in cmd.fields_set:
                        description = sanitize_optional(cmd.description, 2000)
                    country = community.country
                    if "country" in cmd.fields_set:
                        country = sanitize_optional(cmd.country, 100)
                    region = community.region
                    if "region" in cmd.fields_set:
                        region = sanitize_optional(cmd.region, 100)
                    republic = community.republic
                    if "republic" in cmd.fields_set:
                        republic = sanitize_optional(cmd.republic, 100)
                    city = community.city
                    if "city" in cmd.fields_set:
                        city = sanitize_optional(cmd.city, 100)
                    updated = replace(
                        community,
                        name=name,
                        description=description,
                        country=country,
                        region=region,
                        republic=republic,
                        city=city,
                        updated_at=now_utc(),
                    )
                    await self._communities.save(updated)
                    result = _details_or_error(await self._communities.get_details(community_id))
        self._logger.info(
            "update_community.completed",
            user_id=str(user_id),
            community_id=str(community_id),
        )
        return result


class DeleteCommunityUseCase:
    def __init__(
        self,
        communities: CommunityRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._communities = communities
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(self, user_id: UUID, community_id: UUID) -> None:
        self._logger.info(
            "delete_community.entering",
            user_id=str(user_id),
            community_id=str(community_id),
        )
        with self._tracer.start_as_current_span("use_case.delete_community"):
            async with self._uow.transaction():
                community = await self._communities.get_for_update(community_id)
                if community is None:
                    raise DomainError("COMMUNITY_NOT_FOUND", "Сообщество не найдено", 404)
                await _require_role(
                    self._communities,
                    community_id,
                    user_id,
                    {CommunityRole.OWNER},
                )
                await self._communities.delete(community_id)
        self._logger.info(
            "delete_community.completed",
            user_id=str(user_id),
            community_id=str(community_id),
        )


class JoinCommunityUseCase:
    def __init__(
        self,
        communities: CommunityRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._communities = communities
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(self, user_id: UUID, community_id: UUID) -> JoinCommunityResult:
        self._logger.info(
            "join_community.entering",
            user_id=str(user_id),
            community_id=str(community_id),
        )
        with self._tracer.start_as_current_span("use_case.join_community"):
            async with self._uow.transaction():
                community = await self._communities.get_for_update(community_id)
                if community is None:
                    raise DomainError("COMMUNITY_NOT_FOUND", "Сообщество не найдено", 404)
                existing = await self._communities.get_member(community_id, user_id)
                if existing is not None:
                    member = await self._communities.get_member_details(
                        community_id,
                        user_id,
                    )
                    if member is None:
                        raise InfraError(details={"community_member": "missing_after_read"})
                    result = JoinCommunityResult(member=member, created=False)
                else:
                    now = now_utc()
                    created_member = CommunityMember(
                        id=uuid4(),
                        community_id=community_id,
                        user_id=user_id,
                        role=CommunityRole.MEMBER,
                        created_at=now,
                        updated_at=now,
                    )
                    await self._communities.add_member(created_member)
                    member = await self._communities.get_member_details(
                        community_id,
                        user_id,
                    )
                    if member is None:
                        raise InfraError(details={"community_member": "missing_after_write"})
                    result = JoinCommunityResult(member=member, created=True)
        self._logger.info(
            "join_community.completed",
            user_id=str(user_id),
            community_id=str(community_id),
            created=result.created,
        )
        return result


class LeaveCommunityUseCase:
    def __init__(
        self,
        communities: CommunityRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._communities = communities
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(self, user_id: UUID, community_id: UUID) -> None:
        self._logger.info(
            "leave_community.entering",
            user_id=str(user_id),
            community_id=str(community_id),
        )
        with self._tracer.start_as_current_span("use_case.leave_community"):
            async with self._uow.transaction():
                community = await self._communities.get_for_update(community_id)
                if community is None:
                    raise DomainError("COMMUNITY_NOT_FOUND", "Сообщество не найдено", 404)
                member = await self._communities.get_member(community_id, user_id)
                if member is None:
                    raise DomainError(
                        "COMMUNITY_MEMBERSHIP_NOT_FOUND",
                        "Участие в сообществе не найдено",
                        404,
                    )
                if member.role == CommunityRole.OWNER:
                    raise DomainError(
                        "COMMUNITY_OWNER_CONFLICT",
                        "Владелец не может покинуть сообщество",
                        409,
                    )
                await self._communities.delete_member(community_id, user_id)
        self._logger.info(
            "leave_community.completed",
            user_id=str(user_id),
            community_id=str(community_id),
        )


class ListCommunityMembersUseCase:
    def __init__(
        self,
        communities: CommunityRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._communities = communities
        self._logger = logger
        self._tracer = tracer

    async def execute(
        self,
        community_id: UUID,
        *,
        cursor: str | None,
        limit: int,
    ) -> CommunityMemberPageDTO:
        self._logger.info(
            "list_community_members.entering",
            community_id=str(community_id),
            limit=limit,
        )
        with self._tracer.start_as_current_span("use_case.list_community_members"):
            validate_limit(limit)
            if await self._communities.get_by_id(community_id) is None:
                raise DomainError("COMMUNITY_NOT_FOUND", "Сообщество не найдено", 404)
            after = decode_community_member_cursor(cursor) if cursor is not None else None
            rows = await self._communities.list_members(
                community_id,
                after=after,
                limit=limit + 1,
            )
            has_more = len(rows) > limit
            items = rows[:limit]
            next_cursor = (
                encode_community_member_cursor(items[-1].created_at, items[-1].id)
                if has_more and items
                else None
            )
            result = CommunityMemberPageDTO(
                items=items,
                next_cursor=next_cursor,
                has_more=has_more,
            )
        self._logger.info(
            "list_community_members.completed",
            community_id=str(community_id),
            result_count=len(result.items),
            has_more=result.has_more,
        )
        return result


class UpdateCommunityMemberRoleUseCase:
    def __init__(
        self,
        communities: CommunityRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._communities = communities
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(
        self,
        user_id: UUID,
        community_id: UUID,
        target_user_id: UUID,
        role: CommunityRole,
    ) -> CommunityMemberDTO:
        self._logger.info(
            "update_community_member_role.entering",
            user_id=str(user_id),
            community_id=str(community_id),
            target_user_id=str(target_user_id),
        )
        with self._tracer.start_as_current_span("use_case.update_community_member_role"):
            if role not in {CommunityRole.ADMIN, CommunityRole.MEMBER}:
                raise validation_error("role", "Допустимые роли: ADMIN, MEMBER")
            async with self._uow.transaction():
                community = await self._communities.get_for_update(community_id)
                if community is None:
                    raise DomainError("COMMUNITY_NOT_FOUND", "Сообщество не найдено", 404)
                await _require_role(
                    self._communities,
                    community_id,
                    user_id,
                    {CommunityRole.OWNER},
                )
                target = await self._communities.get_member(community_id, target_user_id)
                if target is None:
                    raise DomainError(
                        "COMMUNITY_MEMBERSHIP_NOT_FOUND",
                        "Участие в сообществе не найдено",
                        404,
                    )
                if target.role == CommunityRole.OWNER:
                    raise DomainError(
                        "COMMUNITY_OWNER_CONFLICT",
                        "Владельца нельзя изменить без передачи владения",
                        409,
                    )
                updated = replace(target, role=role, updated_at=now_utc())
                await self._communities.save_member(updated)
                details = await self._communities.get_member_details(
                    community_id,
                    target_user_id,
                )
                if details is None:
                    raise InfraError(details={"community_member": "missing_after_write"})
        self._logger.info(
            "update_community_member_role.completed",
            community_id=str(community_id),
            target_user_id=str(target_user_id),
        )
        return details


class RemoveCommunityMemberUseCase:
    def __init__(
        self,
        communities: CommunityRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._communities = communities
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(
        self,
        user_id: UUID,
        community_id: UUID,
        target_user_id: UUID,
    ) -> None:
        self._logger.info(
            "remove_community_member.entering",
            user_id=str(user_id),
            community_id=str(community_id),
            target_user_id=str(target_user_id),
        )
        with self._tracer.start_as_current_span("use_case.remove_community_member"):
            async with self._uow.transaction():
                community = await self._communities.get_for_update(community_id)
                if community is None:
                    raise DomainError("COMMUNITY_NOT_FOUND", "Сообщество не найдено", 404)
                actor = await _require_role(
                    self._communities,
                    community_id,
                    user_id,
                    {CommunityRole.OWNER, CommunityRole.ADMIN},
                )
                target = await self._communities.get_member(community_id, target_user_id)
                if target is None:
                    raise DomainError(
                        "COMMUNITY_MEMBERSHIP_NOT_FOUND",
                        "Участие в сообществе не найдено",
                        404,
                    )
                if target.role == CommunityRole.OWNER:
                    raise DomainError(
                        "COMMUNITY_OWNER_CONFLICT",
                        "Владельца нельзя удалить без передачи владения",
                        409,
                    )
                if target.role != CommunityRole.MEMBER:
                    if actor.role == CommunityRole.ADMIN:
                        raise DomainError(
                            "FORBIDDEN", "Администратор удаляет только участников", 403
                        )
                    raise DomainError("FORBIDDEN", "Сначала снимите роль администратора", 403)
                await self._communities.delete_member(community_id, target_user_id)
        self._logger.info(
            "remove_community_member.completed",
            community_id=str(community_id),
            target_user_id=str(target_user_id),
        )


class TransferCommunityOwnershipUseCase:
    def __init__(
        self,
        communities: CommunityRepository,
        users: UserRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._communities = communities
        self._users = users
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(
        self,
        user_id: UUID,
        community_id: UUID,
        new_owner_id: UUID,
    ) -> CommunityDTO:
        self._logger.info(
            "transfer_community_ownership.entering",
            user_id=str(user_id),
            community_id=str(community_id),
            new_owner_id=str(new_owner_id),
        )
        with self._tracer.start_as_current_span("use_case.transfer_community_ownership"):
            async with self._uow.transaction():
                community = await self._communities.get_for_update(community_id)
                if community is None:
                    raise DomainError("COMMUNITY_NOT_FOUND", "Сообщество не найдено", 404)
                old_owner = await _require_role(
                    self._communities,
                    community_id,
                    user_id,
                    {CommunityRole.OWNER},
                )
                if new_owner_id == user_id:
                    raise DomainError(
                        "VALIDATION_ERROR",
                        "Новый владелец должен отличаться от текущего",
                        422,
                        {
                            "errors": [
                                {
                                    "loc": ["body", "new_owner_id"],
                                    "msg": "Укажите другого участника",
                                }
                            ]
                        },
                    )
                new_owner = await self._communities.get_member(community_id, new_owner_id)
                if new_owner is None:
                    raise DomainError(
                        "COMMUNITY_MEMBERSHIP_NOT_FOUND",
                        "Участие в сообществе не найдено",
                        404,
                    )
                new_owner_user = await self._users.get_by_id(new_owner_id)
                if new_owner_user is None or not new_owner_user.is_active:
                    raise DomainError(
                        "COMMUNITY_MEMBERSHIP_NOT_FOUND",
                        "Активный участник сообщества не найден",
                        404,
                    )
                now = now_utc()
                await self._communities.save_member(
                    replace(old_owner, role=CommunityRole.ADMIN, updated_at=now)
                )
                await self._communities.save_member(
                    replace(new_owner, role=CommunityRole.OWNER, updated_at=now)
                )
                updated = replace(
                    community,
                    owner_id=new_owner_id,
                    updated_at=now,
                )
                await self._communities.save(updated)
                result = _details_or_error(await self._communities.get_details(community_id))
        self._logger.info(
            "transfer_community_ownership.completed",
            community_id=str(community_id),
            new_owner_id=str(new_owner_id),
        )
        return result
