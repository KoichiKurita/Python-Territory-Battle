"""認証API（ゲストログイン・リフレッシュ・ログアウト・ニックネーム変更）."""

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Response, status

from game_server.auth.dependencies import (
    get_current_user,
    get_session_store,
    get_token_service,
    unauthorized,
)
from game_server.auth.schemas import (
    AuthUser,
    GuestLoginRequest,
    NicknameUpdateRequest,
    TokenResponse,
)
from game_server.auth.sessions import IssuedRefreshToken, SessionStore
from game_server.auth.tokens import TokenService
from game_server.config import Settings
from game_server.db.models import User
from game_server.deps import get_app_settings
from game_server.ratelimit.dependencies import rate_limit
from game_server.ratelimit.limiter import Rule

router = APIRouter(prefix="/api", tags=["auth"])

REFRESH_COOKIE = "tb_refresh"
REFRESH_COOKIE_PATH = "/api/auth"  # リフレッシュ・ログアウトのAPIにだけ送られる

# 同じ回線を共有する人たち（会社・学校など）も遊べるよう、余裕を持たせる
GUEST_RULE = Rule("guest", capacity=10, per_minute=10)
REFRESH_RULE = Rule("refresh", capacity=30, per_minute=60)
Tokens = Annotated[TokenService, Depends(get_token_service)]
Store = Annotated[SessionStore, Depends(get_session_store)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]
CurrentUser = Annotated[AuthUser, Depends(get_current_user)]
RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE)]


@router.post(
    "/auth/guest",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(GUEST_RULE))],
)
async def login_as_guest(
    body: GuestLoginRequest,
    response: Response,
    tokens: Tokens,
    store: Store,
    settings: AppSettings,
) -> TokenResponse:
    """ゲストユーザーを登録し、アクセストークンとリフレッシュトークン（Cookie）を発行する."""
    user = await store.register_guest(body.nickname)
    issued = await store.issue(user.id)
    await store.commit()
    _set_refresh_cookie(response, issued, settings)
    return _token_response(tokens, user)


@router.post("/auth/refresh", dependencies=[Depends(rate_limit(REFRESH_RULE))])
async def refresh(
    response: Response,
    tokens: Tokens,
    store: Store,
    settings: AppSettings,
    refresh_token: RefreshCookie = None,
) -> TokenResponse:
    """リフレッシュトークンを使い捨てで交換し、新しいアクセストークンを返す."""
    if not refresh_token:
        raise unauthorized()
    result = await store.rotate(refresh_token)
    await store.commit()  # 再利用を検知したときの一括失効も確定させる
    if result is None:
        raise unauthorized()
    user, issued = result
    _set_refresh_cookie(response, issued, settings)
    return _token_response(tokens, user)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(response: Response, store: Store, refresh_token: RefreshCookie = None) -> None:
    """リフレッシュトークンを失効させ、Cookieを削除する."""
    if refresh_token:
        await store.revoke(refresh_token)
        await store.commit()
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH)


@router.get("/me")
async def read_me(user: CurrentUser) -> AuthUser:
    """トークンの持ち主を返す."""
    return user


@router.patch("/me")
async def update_me(
    body: NicknameUpdateRequest,
    user: CurrentUser,
    tokens: Tokens,
    store: Store,
) -> TokenResponse:
    """ニックネームを変更し、新しい名前を含むアクセストークンを返す."""
    updated = await store.update_nickname(user.id, body.nickname)
    if updated is None:
        raise unauthorized()
    await store.commit()
    return _token_response(tokens, updated)


def _token_response(tokens: TokenService, user: User) -> TokenResponse:
    auth_user = AuthUser(id=user.id, nickname=user.nickname)
    access_token, expires_in = tokens.issue(auth_user)
    return TokenResponse(access_token=access_token, expires_in=expires_in, user=auth_user)


def _set_refresh_cookie(response: Response, issued: IssuedRefreshToken, settings: Settings) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        issued.token,
        max_age=settings.refresh_ttl_days * 24 * 60 * 60,
        path=REFRESH_COOKIE_PATH,
        httponly=True,  # JavaScriptから読めない（XSSで盗まれにくい）
        secure=settings.is_production,  # 本番はHTTPSのときだけ送る
        samesite="strict",  # 別サイトからのリクエストには付けない（CSRF対策）
    )
