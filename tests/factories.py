# RFC-011 (INV-11-04): фабрики тестовых данных на factory_boy.
# Хардкод тестовых данных запрещён — все сущности генерируются.

import uuid
from datetime import datetime, timedelta

import bcrypt
import factory
from factory.alchemy import SQLAlchemyModelFactory
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import now_utc
from app.infrastructure.persistence.models import UserORM, UserProfileORM

# Пароль, захешированный в фабриках; используется тестами для логина.
TEST_PASSWORD = "Str0ngPass!"


def _hash_password(password: str) -> str:
    # rounds=4 — ускорение тестов; в проде используется 12 (BcryptPasswordHasher).
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=4)).decode("utf-8")


# INV-G04: bcrypt синхронный и не должен вызываться внутри async `seed_user`;
# хеш считается один раз на уровне модуля, а фабрика переиспользует строку.
_TEST_PASSWORD_HASH = _hash_password(TEST_PASSWORD)


class UserFactory(SQLAlchemyModelFactory):
    """Фабрика пользователя (build-only: сессия добавляется вручную в seed_user)."""

    class Meta:
        model = UserORM

    id = factory.LazyFunction(uuid.uuid4)
    username = factory.LazyFunction(lambda: f"seeded_{uuid.uuid4().hex[:10]}")
    email = factory.LazyFunction(lambda: f"{uuid.uuid4().hex[:10]}@example.com")
    hashed_password = _TEST_PASSWORD_HASH
    is_active = True


class UserProfileFactory(SQLAlchemyModelFactory):
    """Фабрика профиля пользователя."""

    class Meta:
        model = UserProfileORM

    user_id = factory.LazyFunction(uuid.uuid4)
    country = "Россия"
    city = "Москва"
    time_zone = "Europe/Moscow"


async def seed_user(session: AsyncSession, *, is_active: bool = True) -> UserORM:
    """Создаёт пользователя с профилем прямо в БД (минует API).

    Возвращает ORM-объект с заполненным id; пароль — TEST_PASSWORD.
    """
    user = UserFactory.build(is_active=is_active)
    session.add(user)
    await session.flush()
    profile = UserProfileFactory.build(user_id=user.id)
    session.add(profile)
    await session.commit()
    return user


class RegisterPayloadFactory(factory.Factory):
    """Payload регистрации (RFC-011-04: тестовые данные генерируются)."""

    class Meta:
        model = dict

    username = factory.LazyFunction(lambda: f"user_{uuid.uuid4().hex[:10]}")
    email = factory.LazyFunction(lambda: f"{uuid.uuid4().hex[:10]}@example.com")
    password = TEST_PASSWORD
    time_zone = "Europe/Moscow"


class EventPayloadFactory(factory.Factory):
    """Payload события (FEAT-001). Поля можно переопределять в тестах."""

    class Meta:
        model = dict

    name = factory.LazyFunction(lambda: f"Событие {uuid.uuid4().hex[:8]}")
    description = "Тренировка на открытом воздухе"
    sport_type_id = factory.LazyFunction(uuid.uuid4)
    access_type = "OPEN"
    starts_at = factory.LazyFunction(
        lambda: (now_utc() + timedelta(days=1)).isoformat().replace("+00:00", "Z")
    )
    ends_at = factory.LazyAttribute(
        lambda obj: (
            (datetime.fromisoformat(obj.starts_at.replace("Z", "+00:00")) + timedelta(hours=1))
            .isoformat()
            .replace("+00:00", "Z")
        )
    )
    time_zone = "Europe/Moscow"
    place_name = "Городской стадион"
    address = "Москва, Спортивная улица, 1"
    latitude = 55.7558
    longitude = 37.6173
    equipment = "Спортивная обувь, вода"
    restrictions = "Участники старше 18 лет"
    max_participants = 10


class CommunityPayloadFactory(factory.Factory):
    """Payload создания сообщества (FEAT-004)."""

    class Meta:
        model = dict

    name = factory.LazyFunction(lambda: f"Сообщество {uuid.uuid4().hex[:8]}")
    description = "Тестовое сообщество"
    kind = "COMMUNITY"
    country = "Россия"
    city = "Москва"


class WorkoutPayloadFactory(factory.Factory):
    """Payload создания тренировки (FEAT-005)."""

    class Meta:
        model = dict

    kind = "RUNNING"
    started_at = factory.LazyFunction(
        lambda: (now_utc() - timedelta(hours=1)).isoformat().replace("+00:00", "Z")
    )
    duration_minutes = 30
    calories = 320
    distance_km = 5.0
    details = {
        "heart_rate_avg": 150,
        "elevation_gain_m": 20.0,
        "rpe": 6,
    }
    notes = "Тестовая тренировка"
