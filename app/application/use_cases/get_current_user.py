# Запрос информации о себе (GET /user/me).

from uuid import UUID

from app.application.dtos import CurrentUserDTO, UserDTO, UserProfileDTO
from app.application.observability import Logger, Tracer
from app.application.ports import RatingConfigRepository, UserRepository
from app.core.exceptions import DomainError


class GetCurrentUserUseCase:
    def __init__(
        self,
        users: UserRepository,
        categories: RatingConfigRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._users = users
        self._categories = categories
        self._logger = logger
        self._tracer = tracer

    async def execute(self, user_id: UUID) -> CurrentUserDTO:
        self._logger.info("get_current_user.entering", user_id=str(user_id))
        with self._tracer.start_as_current_span("use_case.get_current_user"):
            result = await self._execute(user_id)
        self._logger.info("get_current_user.completed", user_id=str(user_id))
        return result

    async def _execute(self, user_id: UUID) -> CurrentUserDTO:
        user = await self._users.get_by_id(user_id)
        if user is None:
            raise DomainError("USER_NOT_FOUND", "Пользователь не найден", 404)
        profile = await self._users.get_profile(user_id)
        if profile is None:
            raise DomainError("PROFILE_NOT_FOUND", "Профиль не найден", 404)
        category = (
            await self._categories.get_category(profile.category_id)
            if profile.category_id is not None
            else None
        )
        return CurrentUserDTO(
            user=UserDTO.from_entity(user),
            profile=UserProfileDTO.from_entity(profile, category),
        )
