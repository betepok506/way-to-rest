# Обновление профиля: страна, регион, республика, город, часовой пояс.
# RFC-013-03: sanitize строк; RFC-008/INV-G17: время — UTC.

from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.application.dtos import UpdateProfileCommand, UserProfileDTO
from app.application.observability import Logger, Tracer
from app.application.ports import RatingConfigRepository, UnitOfWork, UserRepository
from app.application.use_cases.common import validation_error
from app.core.exceptions import DomainError
from app.core.validation import sanitize_string

_PROFILE_FIELDS = frozenset(
    {
        "country",
        "region",
        "republic",
        "city",
        "time_zone",
        "first_name",
        "last_name",
        "middle_name",
    }
)


class UpdateProfileUseCase:
    """Частичное обновление профиля; clear_fields явно очищают поля."""

    def __init__(
        self,
        users: UserRepository,
        categories: RatingConfigRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._users = users
        self._categories = categories
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(self, user_id: UUID, cmd: UpdateProfileCommand) -> UserProfileDTO:
        self._logger.info(
            "update_profile.entering",
            user_id=str(user_id),
            fields=[
                name
                for name, value in (
                    ("country", cmd.country),
                    ("region", cmd.region),
                    ("republic", cmd.republic),
                    ("city", cmd.city),
                    ("time_zone", cmd.time_zone),
                    ("first_name", cmd.first_name),
                    ("last_name", cmd.last_name),
                    ("middle_name", cmd.middle_name),
                    ("category", cmd.category),
                )
                if value is not None
            ],
            clear_fields=list(cmd.clear_fields),
        )
        with self._tracer.start_as_current_span("use_case.update_profile"):
            async with self._uow.transaction():
                result = await self._execute(user_id, cmd)
        self._logger.info("update_profile.completed", user_id=str(user_id))
        return result

    async def _execute(self, user_id: UUID, cmd: UpdateProfileCommand) -> UserProfileDTO:
        unknown_clear_fields = set(cmd.clear_fields) - _PROFILE_FIELDS
        if unknown_clear_fields:
            raise validation_error("clear_fields", "Недопустимое поле профиля")
        provided_fields = {
            name
            for name, value in (
                ("country", cmd.country),
                ("region", cmd.region),
                ("republic", cmd.republic),
                ("city", cmd.city),
                ("time_zone", cmd.time_zone),
                ("first_name", cmd.first_name),
                ("last_name", cmd.last_name),
                ("middle_name", cmd.middle_name),
            )
            if value is not None
        }
        if set(cmd.clear_fields) & provided_fields:
            raise validation_error(
                "clear_fields",
                "Нельзя одновременно изменить и очистить поле",
            )

        if cmd.time_zone is not None:
            try:
                ZoneInfo(cmd.time_zone)
            except (ZoneInfoNotFoundError, ValueError) as exc:
                raise DomainError(
                    "INVALID_TIME_ZONE",
                    "Некорректный часовой пояс",
                    422,
                    {"field": "time_zone"},
                ) from exc

        category_id = None
        if cmd.category is not None:
            category_code = sanitize_string(cmd.category, 32).upper()
            category = (
                await self._categories.get_category_by_code(category_code)
                if category_code
                else None
            )
            if category is None:
                raise validation_error("category", "Выберите существующую категорию")
            category_id = category.id

        profile = await self._users.update_profile(
            user_id,
            country=sanitize_string(cmd.country, 100) if cmd.country else None,
            region=sanitize_string(cmd.region, 100) if cmd.region else None,
            republic=sanitize_string(cmd.republic, 100) if cmd.republic else None,
            city=sanitize_string(cmd.city, 100) if cmd.city else None,
            time_zone=sanitize_string(cmd.time_zone, 64) if cmd.time_zone else None,
            first_name=(sanitize_string(cmd.first_name, 100) if cmd.first_name else None),
            last_name=sanitize_string(cmd.last_name, 100) if cmd.last_name else None,
            middle_name=(sanitize_string(cmd.middle_name, 100) if cmd.middle_name else None),
            category_id=category_id,
            clear_fields=frozenset(cmd.clear_fields),
        )
        if profile is None:
            raise DomainError("USER_NOT_FOUND", "Пользователь не найден", 404)
        category = (
            await self._categories.get_category(profile.category_id)
            if profile.category_id is not None
            else None
        )
        return UserProfileDTO.from_entity(profile, category)
