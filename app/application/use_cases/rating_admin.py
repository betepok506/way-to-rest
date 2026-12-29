# FEAT-015: администрирование коэффициентов, категорий и титулов рейтинга.

import re
from decimal import Decimal
from uuid import UUID, uuid4

from app.application.dtos import (
    AdminOverviewDTO,
    CreateParticipantCategoryCommand,
    CreateRatingTitleCommand,
    CreateSportFieldCommand,
    ParticipantCategoryDTO,
    RatingTitleDTO,
    SportRatingFieldDTO,
    UpdateParticipantCategoryCommand,
    UpdateRatingTitleCommand,
    UpdateSportFieldCommand,
)
from app.application.observability import Logger, Tracer
from app.application.ports import (
    AdminStatsRepository,
    RatingConfigRepository,
)
from app.application.use_cases.common import sanitize_required, validation_error
from app.core.exceptions import DomainError
from app.core.time import now_utc
from app.core.validation import sanitize_string
from app.domain.entities import (
    ParticipantCategory,
    RatingSport,
    RatingTitle,
    SportRatingField,
    WorkoutKind,
)

_CODE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{1,31}$")
_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
_MAX_COEFFICIENT = Decimal("1000000")


def _validate_coefficient(value: Decimal, *, positive: bool) -> None:
    minimum_ok = value > 0 if positive else value >= 0
    if not minimum_ok or value > _MAX_COEFFICIENT:
        raise validation_error("coefficient", "Недопустимый коэффициент")


def _category_code(value: str) -> str:
    raw = sanitize_string(value, 32)
    if not _CODE_RE.fullmatch(raw):
        raise validation_error(
            "code",
            "Код: латиница, цифры и _, от 2 до 32 символов, начинается с буквы",
        )
    return raw.upper()


def _color(value: str) -> str:
    raw = sanitize_string(value, 7)
    if not _COLOR_RE.fullmatch(raw):
        raise validation_error("color", "Цвет должен быть в формате #RRGGBB")
    return raw.upper()


def _title_name(value: str) -> str:
    return sanitize_required(value, "title", 100)


class GetAdminOverviewUseCase:
    def __init__(
        self,
        stats: AdminStatsRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._stats = stats
        self._logger = logger
        self._tracer = tracer

    async def execute(self) -> AdminOverviewDTO:
        self._logger.info("get_admin_overview.entering")
        with self._tracer.start_as_current_span("use_case.get_admin_overview"):
            result = await self._stats.get_counts()
        self._logger.info(
            "get_admin_overview.completed",
            active_users_count=result.active_users_count,
        )
        return result


class ListSportFieldsUseCase:
    def __init__(
        self,
        config: RatingConfigRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._config = config
        self._logger = logger
        self._tracer = tracer

    async def execute(self, sport: WorkoutKind) -> list[SportRatingFieldDTO]:
        self._logger.info("list_sport_fields.entering", sport=sport.value)
        with self._tracer.start_as_current_span("use_case.list_sport_fields"):
            fields = await self._config.list_sport_fields(sport)
        return [SportRatingFieldDTO.from_entity(field) for field in fields]


class CreateSportFieldUseCase:
    def __init__(
        self,
        config: RatingConfigRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._config = config
        self._logger = logger
        self._tracer = tracer

    async def execute(self, cmd: CreateSportFieldCommand) -> SportRatingFieldDTO:
        self._logger.info(
            "create_sport_field.entering",
            sport=cmd.sport.value,
            metric=cmd.metric.value,
        )
        _validate_coefficient(cmd.coefficient, positive=False)
        with self._tracer.start_as_current_span("use_case.create_sport_field"):
            existing = await self._config.get_sport_field_by_metric(
                cmd.sport,
                cmd.metric,
            )
            if existing is not None:
                raise DomainError(
                    "RATING_FIELD_EXISTS",
                    "Поле вида уже существует",
                    409,
                )
            now = now_utc()
            field = SportRatingField(
                id=uuid4(),
                sport=cmd.sport,
                metric=cmd.metric,
                coefficient=cmd.coefficient,
                created_at=now,
                updated_at=now,
            )
            await self._config.add_sport_field(field)
        return SportRatingFieldDTO.from_entity(field)


class UpdateSportFieldUseCase:
    def __init__(
        self,
        config: RatingConfigRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._config = config
        self._logger = logger
        self._tracer = tracer

    async def execute(self, cmd: UpdateSportFieldCommand) -> SportRatingFieldDTO:
        _validate_coefficient(cmd.coefficient, positive=False)
        with self._tracer.start_as_current_span("use_case.update_sport_field"):
            field = await self._config.update_sport_field(
                cmd.field_id,
                cmd.coefficient,
            )
        if field is None:
            raise DomainError("RATING_FIELD_NOT_FOUND", "Поле вида не найдено", 404)
        return SportRatingFieldDTO.from_entity(field)


class DeleteSportFieldUseCase:
    def __init__(
        self,
        config: RatingConfigRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._config = config
        self._logger = logger
        self._tracer = tracer

    async def execute(self, field_id: UUID) -> None:
        with self._tracer.start_as_current_span("use_case.delete_sport_field"):
            deleted = await self._config.delete_sport_field(field_id)
        if not deleted:
            raise DomainError("RATING_FIELD_NOT_FOUND", "Поле вида не найдено", 404)


class ListParticipantCategoriesUseCase:
    def __init__(
        self,
        config: RatingConfigRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._config = config
        self._logger = logger
        self._tracer = tracer

    async def execute(self) -> list[ParticipantCategoryDTO]:
        with self._tracer.start_as_current_span("use_case.list_participant_categories"):
            categories = await self._config.list_categories()
        return [ParticipantCategoryDTO.from_entity(category) for category in categories]


class CreateParticipantCategoryUseCase:
    def __init__(
        self,
        config: RatingConfigRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._config = config
        self._logger = logger
        self._tracer = tracer

    async def execute(self, cmd: CreateParticipantCategoryCommand) -> ParticipantCategoryDTO:
        self._logger.info("create_participant_category.entering")
        code = _category_code(cmd.code)
        name = sanitize_required(cmd.name, "name", 100)
        _validate_coefficient(cmd.coefficient, positive=True)
        with self._tracer.start_as_current_span("use_case.create_participant_category"):
            if await self._config.get_category_by_code(code) is not None:
                raise DomainError(
                    "PARTICIPANT_CATEGORY_EXISTS",
                    "Категория с таким кодом уже существует",
                    409,
                )
            if await self._config.get_category_by_name(name) is not None:
                raise DomainError(
                    "PARTICIPANT_CATEGORY_EXISTS",
                    "Категория с таким названием уже существует",
                    409,
                )
            categories = await self._config.list_categories()
            next_order = max((item.sort_order for item in categories), default=0) + 1
            now = now_utc()
            category = ParticipantCategory(
                id=uuid4(),
                code=code,
                name=name,
                coefficient=cmd.coefficient,
                sort_order=next_order,
                created_at=now,
                updated_at=now,
            )
            await self._config.add_category(category)
        return ParticipantCategoryDTO.from_entity(category)


class UpdateParticipantCategoryUseCase:
    def __init__(
        self,
        config: RatingConfigRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._config = config
        self._logger = logger
        self._tracer = tracer

    async def execute(
        self,
        cmd: UpdateParticipantCategoryCommand,
    ) -> ParticipantCategoryDTO:
        if cmd.name is None and cmd.coefficient is None:
            raise validation_error("name", "Укажите новое название или коэффициент")
        name = sanitize_required(cmd.name, "name", 100) if cmd.name is not None else None
        if cmd.coefficient is not None:
            _validate_coefficient(cmd.coefficient, positive=True)
        with self._tracer.start_as_current_span("use_case.update_participant_category"):
            current = await self._config.get_category(cmd.category_id)
            if current is None:
                raise DomainError(
                    "PARTICIPANT_CATEGORY_NOT_FOUND",
                    "Категория не найдена",
                    404,
                )
            if name is not None:
                duplicate = await self._config.get_category_by_name(name)
                if duplicate is not None and duplicate.id != current.id:
                    raise DomainError(
                        "PARTICIPANT_CATEGORY_EXISTS",
                        "Категория с таким названием уже существует",
                        409,
                    )
            updated = await self._config.update_category(
                cmd.category_id,
                name=name,
                coefficient=cmd.coefficient,
            )
        if updated is None:
            raise DomainError(
                "PARTICIPANT_CATEGORY_NOT_FOUND",
                "Категория не найдена",
                404,
            )
        return ParticipantCategoryDTO.from_entity(updated)


class DeleteParticipantCategoryUseCase:
    def __init__(
        self,
        config: RatingConfigRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._config = config
        self._logger = logger
        self._tracer = tracer

    async def execute(self, category_id: UUID) -> None:
        with self._tracer.start_as_current_span("use_case.delete_participant_category"):
            current = await self._config.get_category(category_id)
            if current is None:
                raise DomainError(
                    "PARTICIPANT_CATEGORY_NOT_FOUND",
                    "Категория не найдена",
                    404,
                )
            in_use = await self._config.count_profiles_with_category(category_id)
            if in_use > 0:
                raise DomainError(
                    "PARTICIPANT_CATEGORY_IN_USE",
                    "Категория назначена пользователям",
                    409,
                )
            deleted = await self._config.delete_category(category_id)
        if not deleted:
            raise DomainError(
                "PARTICIPANT_CATEGORY_NOT_FOUND",
                "Категория не найдена",
                404,
            )


class ListRatingTitlesUseCase:
    def __init__(
        self,
        config: RatingConfigRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._config = config
        self._logger = logger
        self._tracer = tracer

    async def execute(self, sport: RatingSport) -> list[RatingTitleDTO]:
        with self._tracer.start_as_current_span("use_case.list_rating_titles"):
            titles = await self._config.list_titles(sport)
        return [RatingTitleDTO.from_entity(title) for title in titles]


class CreateRatingTitleUseCase:
    def __init__(
        self,
        config: RatingConfigRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._config = config
        self._logger = logger
        self._tracer = tracer

    async def execute(self, cmd: CreateRatingTitleCommand) -> RatingTitleDTO:
        self._logger.info(
            "create_rating_title.entering",
            sport=cmd.sport.value,
        )
        title = _title_name(cmd.title)
        color = _color(cmd.color)
        if cmd.min_points < 0:
            raise validation_error("min_points", "Порог не может быть отрицательным")
        with self._tracer.start_as_current_span("use_case.create_rating_title"):
            if (
                await self._config.get_title_by_min_points(
                    cmd.sport,
                    cmd.min_points,
                )
                is not None
            ):
                raise DomainError(
                    "RATING_TITLE_EXISTS",
                    "Титул с таким порогом уже существует",
                    409,
                )
            if await self._config.get_title_by_name(cmd.sport, title) is not None:
                raise DomainError(
                    "RATING_TITLE_EXISTS",
                    "Титул с таким названием уже существует",
                    409,
                )
            now = now_utc()
            rating_title = RatingTitle(
                id=uuid4(),
                sport=cmd.sport,
                title=title,
                color=color,
                min_points=cmd.min_points,
                created_at=now,
                updated_at=now,
            )
            await self._config.add_title(rating_title)
        return RatingTitleDTO.from_entity(rating_title)


class UpdateRatingTitleUseCase:
    def __init__(
        self,
        config: RatingConfigRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._config = config
        self._logger = logger
        self._tracer = tracer

    async def execute(self, cmd: UpdateRatingTitleCommand) -> RatingTitleDTO:
        if cmd.title is None and cmd.color is None and cmd.min_points is None:
            raise validation_error("title", "Укажите хотя бы одно поле титула")
        title = _title_name(cmd.title) if cmd.title is not None else None
        color = _color(cmd.color) if cmd.color is not None else None
        if cmd.min_points is not None and cmd.min_points < 0:
            raise validation_error("min_points", "Порог не может быть отрицательным")
        with self._tracer.start_as_current_span("use_case.update_rating_title"):
            current = await self._config.get_title(cmd.title_id)
            if current is None:
                raise DomainError("RATING_TITLE_NOT_FOUND", "Титул не найден", 404)
            if title is not None:
                duplicate_name = await self._config.get_title_by_name(
                    current.sport,
                    title,
                )
                if duplicate_name is not None and duplicate_name.id != current.id:
                    raise DomainError(
                        "RATING_TITLE_EXISTS",
                        "Титул с таким названием уже существует",
                        409,
                    )
            if cmd.min_points is not None:
                duplicate_points = await self._config.get_title_by_min_points(
                    current.sport,
                    cmd.min_points,
                )
                if duplicate_points is not None and duplicate_points.id != current.id:
                    raise DomainError(
                        "RATING_TITLE_EXISTS",
                        "Титул с таким порогом уже существует",
                        409,
                    )
            updated = await self._config.update_title(
                cmd.title_id,
                title=title,
                color=color,
                min_points=cmd.min_points,
            )
        if updated is None:
            raise DomainError("RATING_TITLE_NOT_FOUND", "Титул не найден", 404)
        return RatingTitleDTO.from_entity(updated)


class DeleteRatingTitleUseCase:
    def __init__(
        self,
        config: RatingConfigRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._config = config
        self._logger = logger
        self._tracer = tracer

    async def execute(self, title_id: UUID) -> None:
        with self._tracer.start_as_current_span("use_case.delete_rating_title"):
            deleted = await self._config.delete_title(title_id)
        if not deleted:
            raise DomainError("RATING_TITLE_NOT_FOUND", "Титул не найден", 404)
