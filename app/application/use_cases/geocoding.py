"""FEAT-010: use case обратного геокодирования адреса события."""

from app.application.dtos import ReverseGeocodeDTO
from app.application.observability import Logger, Tracer
from app.application.ports import ReverseGeocoder
from app.application.use_cases.common import validation_error
from app.core.exceptions import DomainError
from app.core.validation import sanitize_string

_ADDRESS_MAX_LENGTH = 500


class ReverseGeocodeUseCase:
    def __init__(
        self,
        geocoder: ReverseGeocoder,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._geocoder = geocoder
        self._logger = logger
        self._tracer = tracer

    async def execute(self, latitude: float, longitude: float) -> ReverseGeocodeDTO:
        self._logger.info("reverse_geocode.entering")
        with self._tracer.start_as_current_span("use_case.reverse_geocode"):
            result = await self._execute(latitude, longitude)
        self._logger.info("reverse_geocode.completed")
        return result

    async def _execute(self, latitude: float, longitude: float) -> ReverseGeocodeDTO:
        if not -90 <= latitude <= 90:
            raise validation_error(
                "latitude",
                "Допустимое значение: -90–90",
                location="query",
            )
        if not -180 <= longitude <= 180:
            raise validation_error(
                "longitude",
                "Допустимое значение: -180–180",
                location="query",
            )

        raw_address = await self._geocoder.reverse(latitude, longitude)
        address = sanitize_string(raw_address or "", _ADDRESS_MAX_LENGTH)
        if not address:
            raise DomainError("ADDRESS_NOT_FOUND", "Адрес не найден", 404)
        return ReverseGeocodeDTO(address=address)
