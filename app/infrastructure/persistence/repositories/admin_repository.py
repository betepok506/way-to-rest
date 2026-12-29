# FEAT-015: агрегаты админки.

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.dtos import AdminOverviewDTO
from app.infrastructure.persistence.models import UserORM


class SqlAdminStatsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_counts(self) -> AdminOverviewDTO:
        users_count = int(
            (await self._session.execute(select(func.count()).select_from(UserORM))).scalar_one()
        )
        active_count = int(
            (
                await self._session.execute(
                    select(func.count()).select_from(UserORM).where(UserORM.is_active.is_(True))
                )
            ).scalar_one()
        )
        return AdminOverviewDTO(
            users_count=users_count,
            active_users_count=active_count,
        )
