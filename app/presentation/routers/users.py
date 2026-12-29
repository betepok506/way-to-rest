# Публичный профиль пользователя по username.

from typing import Annotated

from fastapi import APIRouter, Path

from app.presentation.api.dependencies import GetPublicProfileUseCaseDep
from app.presentation.schemas.user import CategoryRefResponse, PublicUserProfileResponse

router = APIRouter(prefix="/api/v2/users", tags=["users"])


@router.get(
    "/{username}",
    response_model=PublicUserProfileResponse,
    summary="Публичный профиль пользователя по username",
)
async def get_public_profile(
    username: Annotated[str, Path(min_length=3, max_length=150)],
    use_case: GetPublicProfileUseCaseDep,
) -> PublicUserProfileResponse:
    profile = await use_case.execute(username)
    return PublicUserProfileResponse(
        id=profile.id,
        username=profile.username,
        country=profile.country,
        region=profile.region,
        republic=profile.republic,
        city=profile.city,
        first_name=profile.first_name,
        last_name=profile.last_name,
        middle_name=profile.middle_name,
        full_name=profile.full_name,
        category=(
            CategoryRefResponse(
                code=profile.category.code,
                name=profile.category.name,
            )
            if profile.category is not None
            else None
        ),
    )
