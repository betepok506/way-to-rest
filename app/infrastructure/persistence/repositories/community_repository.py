# Сообщества, группы, федерации и их участники.

from uuid import UUID

from sqlalchemy import CursorResult, Select, and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.application.dtos import (
    CommunityDTO,
    CommunityFilters,
    CommunityMemberDTO,
)
from app.application.pagination import CommunityCursor, CommunityMemberCursor
from app.domain.entities import (
    Community,
    CommunityKind,
    CommunityMember,
    CommunityRole,
)
from app.infrastructure.logging import get_logger
from app.infrastructure.persistence.database import write_transaction
from app.infrastructure.persistence.models import (
    CommunityMemberORM,
    CommunityORM,
)

logger = get_logger(__name__)


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _normalized(value: str) -> str:
    return " ".join(value.strip().lower().split())


def _to_domain_community(orm: CommunityORM) -> Community:
    return Community(
        id=orm.id,
        name=orm.name,
        description=orm.description,
        kind=CommunityKind(orm.kind),
        owner_id=orm.owner_id,
        country=orm.country,
        region=orm.region,
        republic=orm.republic,
        city=orm.city,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _to_dto_community(orm: CommunityORM) -> CommunityDTO:
    return CommunityDTO(
        id=orm.id,
        name=orm.name,
        description=orm.description,
        kind=CommunityKind(orm.kind),
        owner_id=orm.owner_id,
        owner_username=orm.owner.username,
        country=orm.country,
        region=orm.region,
        republic=orm.republic,
        city=orm.city,
        members_count=orm.members_count,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _to_domain_member(orm: CommunityMemberORM) -> CommunityMember:
    return CommunityMember(
        id=orm.id,
        community_id=orm.community_id,
        user_id=orm.user_id,
        role=CommunityRole(orm.role),
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _to_dto_member(orm: CommunityMemberORM) -> CommunityMemberDTO:
    return CommunityMemberDTO(
        id=orm.id,
        community_id=orm.community_id,
        user_id=orm.user_id,
        username=orm.user.username,
        role=CommunityRole(orm.role),
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _details_select() -> Select[CommunityORM]:
    return select(CommunityORM).options(joinedload(CommunityORM.owner))


class SqlCommunityRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, community: Community, owner_member: CommunityMember) -> None:
        logger.info(
            "community_repository.add.entering",
            community_id=str(community.id),
            owner_id=str(community.owner_id),
        )
        async with write_transaction(self._session):
            self._session.add(
                CommunityORM(
                    id=community.id,
                    name=community.name,
                    description=community.description,
                    kind=community.kind.value,
                    owner_id=community.owner_id,
                    country=community.country,
                    region=community.region,
                    republic=community.republic,
                    city=community.city,
                    created_at=community.created_at,
                    updated_at=community.updated_at,
                )
            )
            await self._session.flush()
            self._session.add(
                CommunityMemberORM(
                    id=owner_member.id,
                    community_id=owner_member.community_id,
                    user_id=owner_member.user_id,
                    role=owner_member.role.value,
                    created_at=owner_member.created_at,
                    updated_at=owner_member.updated_at,
                )
            )
        logger.info(
            "community_repository.add.completed",
            community_id=str(community.id),
        )

    async def get_by_id(self, community_id: UUID) -> Community | None:
        logger.info("community_repository.get_by_id.entering", community_id=str(community_id))
        result = await self._session.execute(
            select(CommunityORM).where(CommunityORM.id == community_id)
        )
        orm = result.scalar_one_or_none()
        logger.info(
            "community_repository.get_by_id.completed",
            community_id=str(community_id),
            found=orm is not None,
        )
        return _to_domain_community(orm) if orm is not None else None

    async def get_for_update(self, community_id: UUID) -> Community | None:
        logger.info(
            "community_repository.get_for_update.entering",
            community_id=str(community_id),
        )
        result = await self._session.execute(
            select(CommunityORM).where(CommunityORM.id == community_id).with_for_update()
        )
        orm = result.scalar_one_or_none()
        logger.info(
            "community_repository.get_for_update.completed",
            community_id=str(community_id),
            found=orm is not None,
        )
        return _to_domain_community(orm) if orm is not None else None

    async def get_details(self, community_id: UUID) -> CommunityDTO | None:
        logger.info(
            "community_repository.get_details.entering",
            community_id=str(community_id),
        )
        result = await self._session.execute(
            _details_select().where(CommunityORM.id == community_id)
        )
        orm = result.unique().scalar_one_or_none()
        logger.info(
            "community_repository.get_details.completed",
            community_id=str(community_id),
            found=orm is not None,
        )
        return _to_dto_community(orm) if orm is not None else None

    async def list_communities(
        self,
        filters: CommunityFilters,
        *,
        after: CommunityCursor | None,
        limit: int,
    ) -> list[CommunityDTO]:
        logger.info(
            "community_repository.list_communities.entering",
            limit=limit,
            has_query=filters.q is not None,
        )
        stmt = _details_select()
        if filters.q is not None:
            stmt = stmt.where(
                CommunityORM.name.ilike(
                    f"%{_escape_like(filters.q)}%",
                    escape="\\",
                )
            )
        if filters.kind is not None:
            stmt = stmt.where(CommunityORM.kind == filters.kind.value)
        if filters.city is not None:
            stmt = stmt.where(
                func.lower(
                    func.regexp_replace(
                        func.btrim(CommunityORM.city),
                        r"\s+",
                        " ",
                        "g",
                    )
                )
                == _normalized(filters.city)
            )
        if filters.region is not None:
            stmt = stmt.where(
                func.lower(
                    func.regexp_replace(
                        func.btrim(CommunityORM.region),
                        r"\s+",
                        " ",
                        "g",
                    )
                )
                == _normalized(filters.region)
            )
        if after is not None:
            stmt = stmt.where(
                or_(
                    CommunityORM.name > after.name,
                    and_(CommunityORM.name == after.name, CommunityORM.id > after.id),
                )
            )
        result = await self._session.execute(
            stmt.order_by(CommunityORM.name, CommunityORM.id).limit(limit)
        )
        rows = [_to_dto_community(orm) for orm in result.unique().scalars().all()]
        logger.info(
            "community_repository.list_communities.completed",
            limit=limit,
            result_count=len(rows),
        )
        return rows

    async def save(self, community: Community) -> None:
        logger.info("community_repository.save.entering", community_id=str(community.id))
        async with write_transaction(self._session):
            orm = await self._session.get(CommunityORM, community.id)
            if orm is not None:
                orm.name = community.name
                orm.description = community.description
                orm.owner_id = community.owner_id
                orm.country = community.country
                orm.region = community.region
                orm.republic = community.republic
                orm.city = community.city
                orm.updated_at = community.updated_at
        logger.info("community_repository.save.completed", community_id=str(community.id))

    async def delete(self, community_id: UUID) -> None:
        logger.info("community_repository.delete.entering", community_id=str(community_id))
        async with write_transaction(self._session) as session:
            result = await session.execute(
                delete(CommunityORM).where(CommunityORM.id == community_id)
            )
        deleted = isinstance(result, CursorResult) and result.rowcount > 0
        logger.info(
            "community_repository.delete.completed",
            community_id=str(community_id),
            deleted=deleted,
        )

    async def get_member(
        self,
        community_id: UUID,
        user_id: UUID,
    ) -> CommunityMember | None:
        logger.info(
            "community_repository.get_member.entering",
            community_id=str(community_id),
            user_id=str(user_id),
        )
        result = await self._session.execute(
            select(CommunityMemberORM).where(
                CommunityMemberORM.community_id == community_id,
                CommunityMemberORM.user_id == user_id,
            )
        )
        orm = result.scalar_one_or_none()
        logger.info(
            "community_repository.get_member.completed",
            community_id=str(community_id),
            user_id=str(user_id),
            found=orm is not None,
        )
        return _to_domain_member(orm) if orm is not None else None

    async def get_member_details(
        self,
        community_id: UUID,
        user_id: UUID,
    ) -> CommunityMemberDTO | None:
        logger.info(
            "community_repository.get_member_details.entering",
            community_id=str(community_id),
            user_id=str(user_id),
        )
        result = await self._session.execute(
            select(CommunityMemberORM)
            .options(joinedload(CommunityMemberORM.user))
            .where(
                CommunityMemberORM.community_id == community_id,
                CommunityMemberORM.user_id == user_id,
            )
        )
        orm = result.unique().scalar_one_or_none()
        logger.info(
            "community_repository.get_member_details.completed",
            community_id=str(community_id),
            user_id=str(user_id),
            found=orm is not None,
        )
        return _to_dto_member(orm) if orm is not None else None

    async def add_member(self, member: CommunityMember) -> None:
        logger.info(
            "community_repository.add_member.entering",
            community_id=str(member.community_id),
            user_id=str(member.user_id),
        )
        async with write_transaction(self._session):
            self._session.add(
                CommunityMemberORM(
                    id=member.id,
                    community_id=member.community_id,
                    user_id=member.user_id,
                    role=member.role.value,
                    created_at=member.created_at,
                    updated_at=member.updated_at,
                )
            )
        logger.info(
            "community_repository.add_member.completed",
            community_id=str(member.community_id),
            user_id=str(member.user_id),
        )

    async def save_member(self, member: CommunityMember) -> None:
        logger.info(
            "community_repository.save_member.entering",
            community_id=str(member.community_id),
            user_id=str(member.user_id),
        )
        async with write_transaction(self._session):
            orm = await self._session.get(CommunityMemberORM, member.id)
            if orm is not None:
                orm.role = member.role.value
                orm.updated_at = member.updated_at
        logger.info(
            "community_repository.save_member.completed",
            community_id=str(member.community_id),
            user_id=str(member.user_id),
        )

    async def delete_member(self, community_id: UUID, user_id: UUID) -> None:
        logger.info(
            "community_repository.delete_member.entering",
            community_id=str(community_id),
            user_id=str(user_id),
        )
        async with write_transaction(self._session):
            await self._session.execute(
                delete(CommunityMemberORM).where(
                    CommunityMemberORM.community_id == community_id,
                    CommunityMemberORM.user_id == user_id,
                )
            )
        logger.info(
            "community_repository.delete_member.completed",
            community_id=str(community_id),
            user_id=str(user_id),
        )

    async def list_members(
        self,
        community_id: UUID,
        *,
        after: CommunityMemberCursor | None,
        limit: int,
    ) -> list[CommunityMemberDTO]:
        logger.info(
            "community_repository.list_members.entering",
            community_id=str(community_id),
            limit=limit,
        )
        stmt = (
            select(CommunityMemberORM)
            .options(joinedload(CommunityMemberORM.user))
            .where(CommunityMemberORM.community_id == community_id)
        )
        if after is not None:
            stmt = stmt.where(
                or_(
                    CommunityMemberORM.created_at > after.created_at,
                    and_(
                        CommunityMemberORM.created_at == after.created_at,
                        CommunityMemberORM.id > after.id,
                    ),
                )
            )
        result = await self._session.execute(
            stmt.order_by(CommunityMemberORM.created_at, CommunityMemberORM.id).limit(limit)
        )
        rows = [_to_dto_member(orm) for orm in result.unique().scalars().all()]
        logger.info(
            "community_repository.list_members.completed",
            community_id=str(community_id),
            result_count=len(rows),
        )
        return rows
