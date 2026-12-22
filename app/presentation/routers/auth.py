# RFC-003: тонкий auth-роутер — вся логика в use cases (INV-G02).

from fastapi import APIRouter, status

from app.application.dtos import AuthenticateCommand, RegisterUserCommand
from app.presentation.api.dependencies import (
    AuthenticateUseCaseDep,
    LogoutUseCaseDep,
    PrincipalDep,
    RegisterUseCaseDep,
)
from app.presentation.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenPairResponse,
)
from app.presentation.schemas.user import MessageResponse, UserResponse

router = APIRouter(prefix="/api/v2/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Регистрация пользователя",
)
async def register(body: RegisterRequest, use_case: RegisterUseCaseDep) -> UserResponse:
    user = await use_case.execute(
        RegisterUserCommand(
            username=body.username,
            email=body.email,
            password=body.password,
            country=body.country,
            region=body.region,
            republic=body.republic,
            city=body.city,
            time_zone=body.time_zone,
        )
    )
    return UserResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        is_active=user.is_active,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


@router.post(
    "/login",
    response_model=TokenPairResponse,
    summary="Аутентификация (username или email + пароль)",
)
async def login(body: LoginRequest, use_case: AuthenticateUseCaseDep) -> TokenPairResponse:
    tokens = await use_case.execute(AuthenticateCommand(login=body.login, password=body.password))
    return TokenPairResponse(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        token_type=tokens.token_type,
        access_expires_at=tokens.access_expires_at,
        refresh_expires_at=tokens.refresh_expires_at,
    )


@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="Выход: отзыв всех refresh-токенов пользователя",
)
async def logout(
    principal: PrincipalDep,
    use_case: LogoutUseCaseDep,
) -> MessageResponse:
    revoked = await use_case.execute(principal.user_id)
    return MessageResponse(message="Все refresh-токены отозваны", revoked_tokens=revoked)
