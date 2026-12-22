# FEAT-001: публичный справочник видов спорта.

from typing import Annotated

from fastapi import APIRouter, Query

from app.application.dtos import SportTypeDTO
from app.presentation.api.dependencies import ListSportTypesUseCaseDep
from app.presentation.schemas.events import (
    PageParams,
    SportTypePageResponse,
    SportTypeResponse,
)

router = APIRouter(prefix="/api/v2/sport-types", tags=["sport-types"])


def _sport_type_response(sport_type: SportTypeDTO) -> SportTypeResponse:
    return SportTypeResponse(
        id=sport_type.id,
        code=sport_type.code,
        name=sport_type.name,
        sort_order=sport_type.sort_order,
    )


@router.get(
    "",
    response_model=SportTypePageResponse,
    summary="Список активных видов спорта",
)
async def list_sport_types(
    params: Annotated[PageParams, Query()],
    use_case: ListSportTypesUseCaseDep,
) -> SportTypePageResponse:
    page = await use_case.execute(cursor=params.cursor, limit=params.limit)
    return SportTypePageResponse(
        items=[_sport_type_response(item) for item in page.items],
        next_cursor=page.next_cursor,
        has_more=page.has_more,
    )
