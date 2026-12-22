# Публичный профиль пользователя по username.

from app.application.dtos import PublicUserProfileDTO
from app.application.observability import Logger, Tracer
from app.application.ports import UserRepository
from app.core.exceptions import DomainError


class GetPublicProfileUseCase:
    def __init__(self, users: UserRepository, logger: Logger, tracer: Tracer) -> None:
        self._users = users
        self._logger = logger
        self._tracer = tracer

    async def execute(self, username: str) -> PublicUserProfileDTO:
        # username — PII, в лог не пишем.
        self._logger.info("get_public_profile.entering")
        with self._tracer.start_as_current_span("use_case.get_public_profile"):
            user = await self._users.get_by_username(username)
            if user is None or not user.is_active:
                raise DomainError("USER_NOT_FOUND", "Пользователь не найден", 404)
            profile = await self._users.get_profile(user.id)
            if profile is None:
                raise DomainError("PROFILE_NOT_FOUND", "Профиль не найден", 404)
            result = PublicUserProfileDTO(
                id=user.id,
                username=user.username,
                country=profile.country,
                region=profile.region,
                republic=profile.republic,
                city=profile.city,
            )
        self._logger.info("get_public_profile.completed", user_id=str(result.id))
        return result
