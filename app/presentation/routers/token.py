# RFC-003/RFC-013-05: роутер жизненного цикла токенов (refresh, verify).

from fastapi import APIRouter

from app.application.dtos import TokenInfoDTO
from app.presentation.api.dependencies import RefreshUseCaseDep, VerifyUseCaseDep
from app.presentation.schemas.auth import (
    RefreshRequest,
    TokenPairResponse,
    TokenVerifyRequest,
    TokenVerifyResponse,
)

router = APIRouter(prefix="/api/v2/token", tags=["token"])


@router.post(
    "/refresh",
    response_model=TokenPairResponse,
    summary="Обновление пары токенов (rotation: старый refresh отзывается)",
)
async def refresh(body: RefreshRequest, use_case: RefreshUseCaseDep) -> TokenPairResponse:
    tokens = await use_case.execute(body.refresh_token)
    return TokenPairResponse(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        token_type=tokens.token_type,
        access_expires_at=tokens.access_expires_at,
        refresh_expires_at=tokens.refresh_expires_at,
    )


@router.post(
    "/verify",
    response_model=TokenVerifyResponse,
    summary="Проверка JWT-токена (валидность, срок, пользователь)",
)
async def verify(body: TokenVerifyRequest, use_case: VerifyUseCaseDep) -> TokenVerifyResponse:
    info: TokenInfoDTO = await use_case.execute(body.token)
    return TokenVerifyResponse(
        valid=info.valid,
        user_id=info.user_id,
        username=info.username,
        token_type=info.token_type,
        expires_at=info.expires_at,
    )
