# RFC-006: репозиторий пользователей. Весь SQL — здесь (INV: запрет SQL в роутерах).
# RFC-006-06: явные транзакции (commit — граница транзакции).

from collections.abc import Callable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import DomainError
from app.core.time import now_utc
from app.domain.entities import User, UserProfile
from app.infrastructure.logging import get_logger
from app.infrastructure.persistence.database import write_transaction
from app.infrastructure.persistence.models import UserORM, UserProfileORM

logger = get_logger(__name__)


def _to_domain_user(orm: UserORM) -> User:
    return User(
        id=orm.id,
        username=orm.username,
        email=orm.email,
        hashed_password=orm.hashed_password,
        is_active=orm.is_active,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _to_domain_profile(orm: UserProfileORM) -> UserProfile:
    return UserProfile(
        user_id=orm.user_id,
        country=orm.country,
        region=orm.region,
        republic=orm.republic,
        city=orm.city,
        time_zone=orm.time_zone,
        updated_at=orm.updated_at,
        first_name=orm.first_name,
        last_name=orm.last_name,
        middle_name=orm.middle_name,
        category_id=orm.category_id,
    )


class SqlUserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def _write(self, operations: Callable[[], None]) -> None:
        """RFC-006-06: закрытие implicit-транзакции и явный begin/commit."""
        async with write_transaction(self._session):
            operations()

    async def get_by_id(self, user_id: UUID) -> User | None:
        logger.info("user_repository.get_by_id.entering", user_id=str(user_id))
        result = await self._session.execute(select(UserORM).where(UserORM.id == user_id))
        orm = result.scalar_one_or_none()
        logger.info(
            "user_repository.get_by_id.completed",
            user_id=str(user_id),
            found=orm is not None,
        )
        return _to_domain_user(orm) if orm else None

    async def get_by_username(self, username: str) -> User | None:
        # INV-001-04: username — PII, значение в лог не пишем.
        logger.info("user_repository.get_by_username.entering")
        result = await self._session.execute(select(UserORM).where(UserORM.username == username))
        orm = result.scalar_one_or_none()
        logger.info(
            "user_repository.get_by_username.completed",
            found=orm is not None,
        )
        return _to_domain_user(orm) if orm else None

    async def get_by_email(self, email: str) -> User | None:
        # INV-001-04: email — PII, значение в лог не пишем.
        logger.info("user_repository.get_by_email.entering")
        result = await self._session.execute(select(UserORM).where(UserORM.email == email))
        orm = result.scalar_one_or_none()
        logger.info(
            "user_repository.get_by_email.completed",
            found=orm is not None,
        )
        return _to_domain_user(orm) if orm else None

    async def add(self, user: User, profile: UserProfile) -> None:
        logger.info("user_repository.add.entering", user_id=str(user.id))

        def _ops() -> None:
            self._session.add(
                UserORM(
                    id=user.id,
                    username=user.username,
                    email=user.email,
                    hashed_password=user.hashed_password,
                    is_active=user.is_active,
                )
            )
            self._session.add(
                UserProfileORM(
                    user_id=user.id,
                    country=profile.country,
                    region=profile.region,
                    republic=profile.republic,
                    city=profile.city,
                    time_zone=profile.time_zone,
                    first_name=profile.first_name,
                    last_name=profile.last_name,
                    middle_name=profile.middle_name,
                    category_id=profile.category_id,
                )
            )

        try:
            await self._write(_ops)
        except IntegrityError as exc:
            logger.warning(
                "user_repository.add.integrity_error",
                user_id=str(user.id),
                exc_info=True,
            )
            raise DomainError(
                "RESOURCE_CONFLICT",
                "Пользователь с таким именем или email уже существует",
                409,
            ) from exc
        logger.info("user_repository.add.completed", user_id=str(user.id))

    async def get_profile(self, user_id: UUID) -> UserProfile | None:
        logger.info("user_repository.get_profile.entering", user_id=str(user_id))
        result = await self._session.execute(
            select(UserProfileORM).where(UserProfileORM.user_id == user_id)
        )
        orm = result.scalar_one_or_none()
        logger.info(
            "user_repository.get_profile.completed",
            user_id=str(user_id),
            found=orm is not None,
        )
        return _to_domain_profile(orm) if orm else None

    async def update_profile(
        self,
        user_id: UUID,
        *,
        country: str | None = None,
        region: str | None = None,
        republic: str | None = None,
        city: str | None = None,
        time_zone: str | None = None,
        first_name: str | None = None,
        last_name: str | None = None,
        middle_name: str | None = None,
        category_id: UUID | None = None,
        clear_fields: frozenset[str] = frozenset(),
    ) -> UserProfile | None:
        logger.info("user_repository.update_profile.entering", user_id=str(user_id))
        result = await self._session.execute(
            select(UserProfileORM).where(UserProfileORM.user_id == user_id)
        )
        orm = result.scalar_one_or_none()
        if orm is None:
            logger.warning(
                "user_repository.update_profile.profile_missing",
                user_id=str(user_id),
            )
            return None

        changes: dict[str, str | None] = {}
        # INV-06-06: изменение — в явной транзакции write_transaction.
        async with write_transaction(self._session):
            for name, value in (
                ("country", country),
                ("region", region),
                ("republic", republic),
                ("city", city),
                ("time_zone", time_zone),
                ("first_name", first_name),
                ("last_name", last_name),
                ("middle_name", middle_name),
            ):
                if name in clear_fields:
                    setattr(orm, name, None)
                    changes[name] = None
                elif value is not None:
                    setattr(orm, name, value)
                    changes[name] = value
            if category_id is not None:
                orm.category_id = category_id
                changes["category_id"] = str(category_id)
            orm.updated_at = now_utc()
        logger.info(
            "user_repository.update_profile.completed",
            user_id=str(user_id),
            fields=list(changes.keys()),
        )
        return _to_domain_profile(orm)
