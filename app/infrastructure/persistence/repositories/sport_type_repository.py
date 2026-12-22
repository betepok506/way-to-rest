# FEAT-001: репозиторий справочника видов спорта.

from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.pagination import SportTypeCursor
from app.domain.entities import SportType
from app.infrastructure.logging import get_logger
from app.infrastructure.persistence.models import SportTypeORM

logger = get_logger(__name__)


def _to_domain(orm: SportTypeORM) -> SportType:
    return SportType(
        id=orm.id,
        code=orm.code,
        name=orm.name,
        is_active=orm.is_active,
        sort_order=orm.sort_order,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


class SqlSportTypeRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, sport_type_id: UUID) -> SportType | None:
        logger.info("sport_type_repository.get_by_id.entering", sport_type_id=str(sport_type_id))
        result = await self._session.execute(
            select(SportTypeORM).where(SportTypeORM.id == sport_type_id)
        )
        orm = result.scalar_one_or_none()
        logger.info(
            "sport_type_repository.get_by_id.completed",
            sport_type_id=str(sport_type_id),
            found=orm is not None,
        )
        return _to_domain(orm) if orm is not None else None

    async def list_active(
        self,
        *,
        after: SportTypeCursor | None,
        limit: int,
    ) -> list[SportType]:
        logger.info("sport_type_repository.list_active.entering", limit=limit)
        stmt = select(SportTypeORM).where(SportTypeORM.is_active.is_(True))
        if after is not None:
            stmt = stmt.where(
                or_(
                    SportTypeORM.sort_order > after.sort_order,
                    and_(
                        SportTypeORM.sort_order == after.sort_order,
                        SportTypeORM.id > after.id,
                    ),
                )
            )
        result = await self._session.execute(
            stmt.order_by(SportTypeORM.sort_order, SportTypeORM.id).limit(limit)
        )
        rows = [_to_domain(orm) for orm in result.scalars().all()]
        logger.info(
            "sport_type_repository.list_active.completed",
            limit=limit,
            result_count=len(rows),
        )
        return rows
