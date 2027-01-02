"""管理者APIの FastAPI 依存関係."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from game_server.admin.roles import Role
from game_server.admin.security import TotpCipher
from game_server.admin.service import AdminAuth
from game_server.config import Settings
from game_server.db.models import Admin
from game_server.deps import get_app_settings, get_db_session

ADMIN_COOKIE = "tb_admin"
ADMIN_COOKIE_PATH = "/api/admin"

AdminCookie = Annotated[str | None, Cookie(alias=ADMIN_COOKIE)]


def protect_response(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


def reject_cross_site(request: Request) -> None:
    """ほかのサイトのページから送られたリクエストを拒否する（CSRF対策）.

    共用のドメイン（*.vs.sakura.ne.jp）で公開しているため、他人のサーバーが「同じサイト」と
    みなされることがある. SameSite Cookieだけに頼らず、同一オリジンであることを確かめる.
    """
    if request.headers.get("Sec-Fetch-Site", "same-origin") not in {"same-origin", "none"}:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="許可されていないリクエストです")


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def get_admin_auth(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> AdminAuth:
    return AdminAuth(session, TotpCipher(settings.jwt_secret.get_secret_value()))


async def get_current_admin(
    auth: Annotated[AdminAuth, Depends(get_admin_auth)], token: AdminCookie = None
) -> Admin:
    admin = await auth.authenticate(token) if token else None
    if admin is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="ログインしてください")
    return admin


def require_role(required: Role) -> Callable[[Admin], Awaitable[Admin]]:
    """指定した権限以上の管理者だけを通す."""

    async def check(admin: Annotated[Admin, Depends(get_current_admin)]) -> Admin:
        if not Role(admin.role).allows(required):
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="この操作の権限がありません")
        return admin

    return check
