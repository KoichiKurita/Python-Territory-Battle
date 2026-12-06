"""認証まわりの FastAPI 依存関係."""

from datetime import timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from game_server.auth.schemas import AuthUser
from game_server.auth.sessions import SessionStore
from game_server.auth.tokens import InvalidTokenError, TokenService
from game_server.config import Settings
from game_server.deps import get_app_settings, get_db_session

_bearer = HTTPBearer(auto_error=False)


def get_token_service(settings: Annotated[Settings, Depends(get_app_settings)]) -> TokenService:
    return TokenService(
        secret=settings.jwt_secret.get_secret_value(),
        ttl=timedelta(minutes=settings.jwt_ttl_minutes),
        issuer=settings.jwt_issuer,
        audience=settings.jwt_audience,
    )


def get_session_store(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> SessionStore:
    return SessionStore(session, ttl=timedelta(days=settings.refresh_ttl_days))


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    tokens: Annotated[TokenService, Depends(get_token_service)],
) -> AuthUser:
    """Authorization: Bearer <token> を検証してユーザーを返す."""
    if credentials is None:
        raise unauthorized()
    try:
        return tokens.verify(credentials.credentials)
    except InvalidTokenError as e:
        raise unauthorized() from e


def unauthorized() -> HTTPException:
    # 期限切れか改ざんかなどの理由は返さない
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="認証が必要です",
        headers={"WWW-Authenticate": "Bearer"},
    )
