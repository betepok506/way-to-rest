# FEAT-001: конкурентные отклики не должны превышать вместимость.

import asyncio
from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.application.use_cases.event_participants import JoinEventUseCase
from app.core.exceptions import DomainError
from app.core.time import now_utc
from app.domain.entities import AccessType, Event
from app.infrastructure.logging import get_logger
from app.infrastructure.persistence.models import (
    EventORM,
    EventParticipantORM,
    SportTypeORM,
    UserORM,
)
from app.infrastructure.persistence.repositories.event_repository import SqlEventRepository
from app.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from app.infrastructure.tracing import get_tracer
from tests.factories import seed_user

logger = get_logger(__name__)


async def test_concurrent_join_does_not_overbook(database_url: str) -> None:
    engine = create_async_engine(database_url, poolclass=NullPool)
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    event: Event | None = None
    event_id: UUID | None = None
    users: list[UserORM] = []

    async def join(user_id: UUID) -> object:
        assert event_id is not None
        async with sessionmaker() as session:
            use_case = JoinEventUseCase(
                events=SqlEventRepository(session),
                uow=SqlAlchemyUnitOfWork(session),
                logger=logger,
                tracer=get_tracer(),
            )
            return await use_case.execute(user_id, event_id)

    try:
        async with sessionmaker() as session:
            author = await seed_user(session)
            first_joiner = await seed_user(session)
            second_joiner = await seed_user(session)
            users = [author, first_joiner, second_joiner]

        async with sessionmaker() as session:
            result = await session.execute(
                select(SportTypeORM).where(SportTypeORM.code == "ATHLETICS")
            )
            sport_type = result.scalar_one()

        now = now_utc()
        event = Event(
            id=uuid4(),
            author_id=author.id,
            name="Конкурентная тренировка",
            description="Проверка вместимости",
            sport_type_id=sport_type.id,
            access_type=AccessType.OPEN,
            starts_at=now + timedelta(days=1),
            ends_at=now + timedelta(days=1, hours=1),
            time_zone=None,
            place_name=None,
            address="Москва, Спортивная улица, 1",
            latitude=55.7558,
            longitude=37.6173,
            equipment=None,
            restrictions=None,
            max_participants=1,
            created_at=now,
            updated_at=now,
        )
        event_id = event.id
        async with sessionmaker() as session:
            await SqlEventRepository(session).add(event)

        results = await asyncio.gather(
            join(first_joiner.id),
            join(second_joiner.id),
            return_exceptions=True,
        )
        successes = [item for item in results if not isinstance(item, Exception)]
        errors = [item for item in results if isinstance(item, DomainError)]
        assert len(successes) == 1
        assert len(errors) == 1
        assert errors[0].error_code == "EVENT_FULL"

        async with sessionmaker() as session:
            count_result = await session.execute(
                select(func.count())
                .select_from(EventParticipantORM)
                .where(EventParticipantORM.event_id == event.id)
            )
            assert count_result.scalar_one() == 1
    finally:
        async with sessionmaker() as session:
            if event is not None:
                await session.execute(delete(EventORM).where(EventORM.id == event.id))
            user_ids = [user.id for user in users]
            if user_ids:
                await session.execute(delete(UserORM).where(UserORM.id.in_(user_ids)))
            await session.commit()
        await engine.dispose()
