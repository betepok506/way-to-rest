# FEAT-010: схемы обратного геокодирования адреса события.

from pydantic import BaseModel, ConfigDict, Field


class ReverseGeocodeParams(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=False)

    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)


class ReverseGeocodeResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    address: str = Field(min_length=1, max_length=500)
