# FEAT-010: роутер обратного геокодирования. Бизнес-логика — в use case.

from typing import Annotated

from fastapi import APIRouter, Query

from app.application.dtos import ReverseGeocodeDTO
from app.presentation.api.dependencies import (
    PrincipalDep,
    ReverseGeocodeUseCaseDep,
)
from app.presentation.schemas.geocoding import (
    ReverseGeocodeParams,
    ReverseGeocodeResponse,
)

router = APIRouter(prefix="/api/v2/geocoding", tags=["geocoding"])


def _response(result: ReverseGeocodeDTO) -> ReverseGeocodeResponse:
    return ReverseGeocodeResponse(address=result.address)


@router.get(
    "/reverse",
    response_model=ReverseGeocodeResponse,
    summary="Получить адрес по координатам",
)
async def reverse_geocode(
    params: Annotated[ReverseGeocodeParams, Query()],
    _: PrincipalDep,
    use_case: ReverseGeocodeUseCaseDep,
) -> ReverseGeocodeResponse:
    return _response(await use_case.execute(params.latitude, params.longitude))
