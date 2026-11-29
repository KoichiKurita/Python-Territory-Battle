"""認証API."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from game_server.auth.dependencies import get_current_user, get_token_service
from game_server.auth.schemas import AuthUser, GuestLoginRequest, TokenResponse
from game_server.auth.tokens import TokenService

router = APIRouter(prefix="/api", tags=["auth"])


@router.post("/auth/guest", status_code=status.HTTP_201_CREATED)
async def login_as_guest(
    body: GuestLoginRequest,
    tokens: Annotated[TokenService, Depends(get_token_service)],
) -> TokenResponse:
    """ニックネームだけでゲストユーザーを発行する."""
    user = AuthUser(id=uuid.uuid4(), nickname=body.nickname)
    access_token, expires_in = tokens.issue(user)
    return TokenResponse(access_token=access_token, expires_in=expires_in, user=user)


@router.get("/me")
async def read_me(user: Annotated[AuthUser, Depends(get_current_user)]) -> AuthUser:
    """トークンの持ち主を返す."""
    return user
