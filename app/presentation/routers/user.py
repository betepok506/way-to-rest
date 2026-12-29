# RFC-003: роутер пользователя — профиль, текущий пользователь, API-ключи.

from fastapi import APIRouter, Request, status

from app.application.dtos import UpdateProfileCommand, UserProfileDTO
from app.presentation.api.dependencies import (
    ApiKeyUseCaseDep,
    CreateApiKeyUseCaseDep,
    CurrentUserUseCaseDep,
    PrincipalDep,
    RevokeApiKeyUseCaseDep,
    UpdateProfileUseCaseDep,
)
from app.presentation.schemas.user import (
    ApiKeyMetadataResponse,
    ApiKeyResponse,
    CategoryRefResponse,
    CurrentUserResponse,
    MessageResponse,
    UpdateProfileRequest,
    UserProfileResponse,
    UserResponse,
)

router = APIRouter(prefix="/api/v2/user", tags=["user"])


def _profile_response(profile: UserProfileDTO) -> UserProfileResponse:
    return UserProfileResponse(
        user_id=profile.user_id,
        country=profile.country,
        region=profile.region,
        republic=profile.republic,
        city=profile.city,
        time_zone=profile.time_zone,
        first_name=profile.first_name,
        last_name=profile.last_name,
        middle_name=profile.middle_name,
        category=(
            CategoryRefResponse(
                code=profile.category.code,
                name=profile.category.name,
            )
            if profile.category is not None
            else None
        ),
        updated_at=profile.updated_at,
    )


@router.get(
    "/me",
    response_model=CurrentUserResponse,
    summary="Информация о текущем пользователе (профиль + данные учётки)",
)
async def get_me(
    request: Request,
    principal: PrincipalDep,
    use_case: CurrentUserUseCaseDep,
) -> CurrentUserResponse:
    data = await use_case.execute(principal.user_id)
    return CurrentUserResponse(
        user=UserResponse(
            id=data.user.id,
            username=data.user.username,
            email=data.user.email,
            is_active=data.user.is_active,
            created_at=data.user.created_at,
            updated_at=data.user.updated_at,
        ),
        profile=_profile_response(data.profile),
        is_admin=request.app.state.settings.is_admin_username(principal.username),
    )


@router.patch(
    "/profile",
    response_model=UserProfileResponse,
    summary="Обновление профиля (страна, регион, республика, город, часовой пояс)",
)
async def update_profile(
    body: UpdateProfileRequest,
    principal: PrincipalDep,
    use_case: UpdateProfileUseCaseDep,
) -> UserProfileResponse:
    profile = await use_case.execute(
        principal.user_id,
        UpdateProfileCommand(
            country=body.country,
            region=body.region,
            republic=body.republic,
            city=body.city,
            time_zone=body.time_zone,
            first_name=body.first_name,
            last_name=body.last_name,
            middle_name=body.middle_name,
            category=body.category,
            clear_fields=tuple(body.clear_fields),
        ),
    )
    return _profile_response(profile)


@router.get(
    "/api-key",
    response_model=ApiKeyMetadataResponse,
    summary="Получить метаданные текущего API-ключа (без секрета)",
)
async def get_api_key(
    principal: PrincipalDep,
    use_case: ApiKeyUseCaseDep,
) -> ApiKeyMetadataResponse:
    metadata = await use_case.execute(principal.user_id)
    return ApiKeyMetadataResponse(created_at=metadata.created_at)


@router.post(
    "/api-key",
    response_model=ApiKeyResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Создать новый API-ключ (секрет возвращается один раз; предыдущий удаляется)",
)
async def create_api_key(
    principal: PrincipalDep,
    use_case: CreateApiKeyUseCaseDep,
) -> ApiKeyResponse:
    key = await use_case.execute(principal.user_id)
    return ApiKeyResponse(key=key.key, created_at=key.created_at)


@router.delete(
    "/api-key",
    response_model=MessageResponse,
    summary="Отозвать API-ключ",
)
async def revoke_api_key(
    principal: PrincipalDep,
    use_case: RevokeApiKeyUseCaseDep,
) -> MessageResponse:
    await use_case.execute(principal.user_id)
    return MessageResponse(message="API-ключ отозван")
