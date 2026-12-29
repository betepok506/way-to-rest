# RFC-005: регистрация пользователя (use case).
# RFC-013-03: sanitize пользовательских строк перед сохранением.
# RFC-013-04: пароль хешируется bcrypt (в адаптере PasswordHasher).

from uuid import uuid4

from app.application.dtos import RegisterUserCommand, UserDTO
from app.application.observability import Logger, Tracer
from app.application.ports import (
    PasswordHasher,
    RatingConfigRepository,
    UnitOfWork,
    UserRepository,
)
from app.core.exceptions import DomainError
from app.core.time import now_utc
from app.core.validation import sanitize_string
from app.domain.entities import User, UserProfile


class RegisterUserUseCase:
    """Регистрация: проверка уникальности, хеширование, создание профиля."""

    def __init__(
        self,
        users: UserRepository,
        categories: RatingConfigRepository,
        hasher: PasswordHasher,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._users = users
        self._categories = categories
        self._hasher = hasher
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(self, cmd: RegisterUserCommand) -> UserDTO:
        # INV-001-04: email/username — PII, в лог только событие.
        self._logger.info("register.entering")
        with self._tracer.start_as_current_span("use_case.register_user"):
            async with self._uow.transaction():
                result = await self._execute(cmd)
        self._logger.info("register.completed", user_id=str(result.id))
        return result

    async def _execute(self, cmd: RegisterUserCommand) -> UserDTO:
        # RFC-013-03: санитизация и нормализация до проверок уникальности.
        username = sanitize_string(cmd.username, 150)
        email = sanitize_string(cmd.email, 254).lower()
        if await self._users.get_by_username(username) is not None:
            raise DomainError(
                "USERNAME_TAKEN",
                "Пользователь с таким именем уже существует",
                409,
                {"field": "username"},
            )
        if await self._users.get_by_email(email) is not None:
            raise DomainError(
                "EMAIL_TAKEN",
                "Пользователь с таким email уже существует",
                409,
                {"field": "email"},
            )

        now = now_utc()
        user_id = uuid4()
        hashed_password = await self._hasher.hash_password(cmd.password)

        user = User(
            id=user_id,
            username=username,
            email=email,
            hashed_password=hashed_password,
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        default_category = await self._categories.get_category_by_code("AMATEUR")
        profile = UserProfile(
            user_id=user_id,
            country=sanitize_string(cmd.country, 100) if cmd.country else None,
            region=sanitize_string(cmd.region, 100) if cmd.region else None,
            republic=sanitize_string(cmd.republic, 100) if cmd.republic else None,
            city=sanitize_string(cmd.city, 100) if cmd.city else None,
            time_zone=sanitize_string(cmd.time_zone, 64) if cmd.time_zone else None,
            updated_at=now,
            category_id=default_category.id if default_category is not None else None,
        )
        await self._users.add(user, profile)

        return UserDTO.from_entity(user)
