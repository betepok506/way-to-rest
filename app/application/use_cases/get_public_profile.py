# Публичный профиль пользователя по username.

from app.application.dtos import PublicUserProfileDTO, RatingCategoryDTO
from app.application.observability import Logger, Tracer
from app.application.ports import RatingConfigRepository, UserRepository
from app.core.exceptions import DomainError


class GetPublicProfileUseCase:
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
            category = (
                await self._categories.get_category(profile.category_id)
                if profile.category_id is not None
                else None
            )
            full_name = (
                " ".join(
                    part
                    for part in (
                        profile.last_name,
                        profile.first_name,
                        profile.middle_name,
                    )
                    if part
                )
                or None
            )
            result = PublicUserProfileDTO(
                id=user.id,
                username=user.username,
                country=profile.country,
                region=profile.region,
                republic=profile.republic,
                city=profile.city,
                first_name=profile.first_name,
                last_name=profile.last_name,
                middle_name=profile.middle_name,
                full_name=full_name,
                category=(
                    RatingCategoryDTO(code=category.code, name=category.name)
                    if category is not None
                    else None
                ),
            )
        self._logger.info("get_public_profile.completed", user_id=str(result.id))
        return result
