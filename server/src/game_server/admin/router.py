"""管理者API（ログイン・監査ログ）."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from game_server.admin.dependencies import (
    ADMIN_COOKIE,
    ADMIN_COOKIE_PATH,
    AdminCookie,
    client_ip,
    get_admin_auth,
    get_current_admin,
    protect_response,
    reject_cross_site,
    require_role,
)
from game_server.admin.roles import Role
from game_server.admin.schemas import (
    AdminResponse,
    AuditLogEntry,
    AuditLogResponse,
    LoginRequest,
)
from game_server.admin.service import SESSION_LIFETIME, AdminAuth
from game_server.auth.sessions import hash_token
from game_server.config import Settings
from game_server.db.models import Admin, AdminAuditLog
from game_server.deps import get_app_settings, get_db_session
from game_server.ratelimit.dependencies import enforce, rate_limit
from game_server.ratelimit.limiter import Rule

router = APIRouter(
    prefix="/api/admin",
    tags=["admin"],
    dependencies=[Depends(reject_cross_site), Depends(protect_response)],
)

# Redisに接続できないときは、総当たりを防げないためログインさせない（fail_open=False）
LOGIN_IP_RULE = Rule("admin-login-ip", capacity=5, per_minute=5, fail_open=False)
LOGIN_USER_RULE = Rule("admin-login-user", capacity=20, per_minute=10, fail_open=False)

Auth = Annotated[AdminAuth, Depends(get_admin_auth)]
CurrentAdmin = Annotated[Admin, Depends(get_current_admin)]


@router.post("/login", dependencies=[Depends(rate_limit(LOGIN_IP_RULE))])
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    auth: Auth,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> AdminResponse:
    # IPを変えながらの総当たりを防ぐ. 名前の欄の入力は、そのままRedisに残さない
    await enforce(request, LOGIN_USER_RULE, hash_token(body.username))
    result = await auth.login(body.username, body.password, body.code, ip=client_ip(request))
    if result is None:
        # どれが間違っているかは伝えない
        detail = "ユーザー名・パスワード・認証コードのいずれかが正しくありません"
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail=detail)
    admin, token = result
    response.set_cookie(
        ADMIN_COOKIE,
        token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        path=ADMIN_COOKIE_PATH,
        httponly=True,
        secure=settings.is_production,
        samesite="strict",
    )
    return AdminResponse.model_validate(admin)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request, response: Response, auth: Auth, admin: CurrentAdmin, token: AdminCookie = None
) -> None:
    await auth.logout(token or "", admin, ip=client_ip(request))
    response.delete_cookie(ADMIN_COOKIE, path=ADMIN_COOKIE_PATH)


@router.get("/me")
async def read_me(admin: CurrentAdmin) -> AdminResponse:
    return AdminResponse.model_validate(admin)


@router.get("/audit-logs", dependencies=[Depends(require_role(Role.ADMIN))])
async def read_audit_logs(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    before: Annotated[int | None, Query(ge=1)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> AuditLogResponse:
    """監査ログを新しい順に返す."""
    query = select(AdminAuditLog).order_by(AdminAuditLog.id.desc()).limit(limit + 1)
    if before is not None:
        query = query.where(AdminAuditLog.id < before)
    rows = list(await session.scalars(query))
    page = rows[:limit]
    return AuditLogResponse(
        entries=[AuditLogEntry.model_validate(row) for row in page],
        next_before=page[-1].id if len(rows) > limit else None,
    )
