# RFC-006: Unit of Work — транзакция на уровне use case.

from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.time import now_utc
from app.domain.entities import ApiKey
from app.infrastructure.persistence.repositories.api_key_repository import (
    SqlApiKeyRepository,
)
from app.infrastructure.persistence.repositories.user_repository import SqlUserRepository
from app.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from app.infrastructure.security.api_keys import Sha256ApiKeyHasher
from tests.factories import UserFactory, UserProfileFactory


async def test_uow_rolls_back_multiple_writes(
    isolated_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    user = UserFactory.build()
    profile = UserProfileFactory.build(user_id=user.id)
    async with isolated_sessionmaker() as session:
        uow = SqlAlchemyUnitOfWork(session)
        with pytest.raises(RuntimeError):
            async with uow.transaction():
                await SqlUserRepository(session).add(user, profile)
                await SqlApiKeyRepository(session, Sha256ApiKeyHasher()).add(
                    ApiKey(
                        user_id=user.id,
                        key_hash=uuid4().hex,
                        created_at=now_utc(),
                    )
                )
                raise RuntimeError("boom")

    async with isolated_sessionmaker() as session:
        assert await SqlUserRepository(session).get_by_id(user.id) is None
