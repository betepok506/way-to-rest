# Проверка токена (аналог wger GET/POST /token/verify).

from app.application.dtos import TokenInfoDTO
from app.application.observability import Logger, Tracer
from app.application.ports import TokenIssuer
from app.core.exceptions import DomainError


class VerifyTokenUseCase:
    """Валидирует JWT и возвращает сведения о нём; иначе 401 (как wger)."""

    def __init__(self, issuer: TokenIssuer, logger: Logger, tracer: Tracer) -> None:
        self._issuer = issuer
        self._logger = logger
        self._tracer = tracer

    async def execute(self, token: str) -> TokenInfoDTO:
        self._logger.info("verify_token.entering", token_length=len(token))
        with self._tracer.start_as_current_span("use_case.verify_token"):
            result = await self._execute(token)
        self._logger.info("verify_token.completed", valid=result.valid)
        return result

    async def _execute(self, token: str) -> TokenInfoDTO:
        decoded = await self._issuer.decode(token)
        if decoded.status == "expired":
            raise DomainError("TOKEN_EXPIRED", "Срок действия токена истёк", 401)
        if decoded.status != "valid" or decoded.token is None:
            raise DomainError("TOKEN_INVALID", "Некорректный токен", 401)

        info = decoded.token
        return TokenInfoDTO(
            valid=True,
            user_id=info.user_id,
            username=info.username,
            token_type=info.token_type,
            expires_at=info.expires_at,
        )
