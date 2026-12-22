# FEAT-001: use case справочника видов спорта.

from app.application.dtos import SportTypeDTO, SportTypePageDTO
from app.application.observability import Logger, Tracer
from app.application.pagination import decode_sport_type_cursor, encode_sport_type_cursor
from app.application.ports import SportTypeRepository
from app.core.exceptions import DomainError


class ListSportTypesUseCase:
    def __init__(
        self,
        sport_types: SportTypeRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._sport_types = sport_types
        self._logger = logger
        self._tracer = tracer

    async def execute(self, *, cursor: str | None, limit: int) -> SportTypePageDTO:
        self._logger.info("list_sport_types.entering", limit=limit)
        with self._tracer.start_as_current_span("use_case.list_sport_types"):
            result = await self._execute(cursor, limit)
        self._logger.info(
            "list_sport_types.completed",
            result_count=len(result.items),
            has_more=result.has_more,
        )
        return result

    async def _execute(self, cursor: str | None, limit: int) -> SportTypePageDTO:
        if not 1 <= limit <= 100:
            raise DomainError(
                "VALIDATION_ERROR",
                "Ошибка валидации данных",
                422,
                {"errors": [{"loc": ["query", "limit"], "msg": "Допустимое значение: 1–100"}]},
            )
        after = decode_sport_type_cursor(cursor) if cursor is not None else None
        rows = await self._sport_types.list_active(after=after, limit=limit + 1)
        has_more = len(rows) > limit
        items = [SportTypeDTO.from_entity(row) for row in rows[:limit]]
        next_cursor = (
            encode_sport_type_cursor(items[-1].sort_order, items[-1].id)
            if has_more and items
            else None
        )
        return SportTypePageDTO(
            items=items,
            next_cursor=next_cursor,
            has_more=has_more,
        )
