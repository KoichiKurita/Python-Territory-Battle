"""管理者のログインとセッション."""

import logging
import secrets
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from cryptography.fernet import InvalidToken
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from game_server.admin import audit
from game_server.admin.security import TotpCipher, match_totp_step, verify_password
from game_server.auth.sessions import hash_token
from game_server.db.models import Admin, AdminSession

logger = logging.getLogger(__name__)

SESSION_LIFETIME = timedelta(hours=8)  # 操作を続けていても、これを過ぎたら再ログイン
IDLE_TIMEOUT = timedelta(minutes=30)
_TOUCH_INTERVAL = timedelta(minutes=1)  # 最終操作時刻の更新を間引く


def _utcnow() -> datetime:
    return datetime.now(UTC)


class AdminAuth:
    def __init__(
        self, session: AsyncSession, cipher: TotpCipher, *, now: Callable[[], datetime] = _utcnow
    ) -> None:
        self._session = session
        self._cipher = cipher
        self._now = now  # テストで時計を差し替えられるようにする

    async def login(
        self, username: str, password: str, code: str, *, ip: str
    ) -> tuple[Admin, str] | None:
        """成功したら管理者とセッショントークンを返す. 失敗の理由は返さない."""
        # 同じコードを同時に2回使われないよう、行をロックする
        admin = await self._session.scalar(
            select(Admin).where(Admin.username == username).with_for_update()
        )
        usable = admin is not None and admin.is_active
        password_ok = await verify_password(admin.password_hash if admin else None, password)
        if admin is None or not usable or not password_ok or not self._use_code(admin, code):
            # 入力された名前は記録しない（名前の欄にパスワードを入れてしまうことがある）
            audit.record(self._session, "login_failed", admin=admin, ip=ip)
            await self._session.commit()
            return None

        now = self._now()
        await self._session.execute(delete(AdminSession).where(AdminSession.expires_at <= now))
        token = secrets.token_urlsafe(32)
        self._session.add(
            AdminSession(
                token_hash=hash_token(token),
                admin_id=admin.id,
                expires_at=now + SESSION_LIFETIME,
                last_seen_at=now,
            )
        )
        audit.record(self._session, "login", admin=admin, ip=ip)
        await self._session.commit()
        return admin, token

    def _use_code(self, admin: Admin, code: str) -> bool:
        """2要素認証のコードを確認する. 一度使ったコードは、有効期限内でも使えない."""
        try:
            totp_secret = self._cipher.decrypt(admin.totp_secret)
        except InvalidToken:
            logger.exception("TOTPの秘密鍵を復号できません（JWT_SECRET を変えた可能性）")
            return False
        step = match_totp_step(totp_secret, code, self._now())
        if step is None or (admin.last_totp_step is not None and step <= admin.last_totp_step):
            return False
        admin.last_totp_step = step
        return True

    async def authenticate(self, token: str) -> Admin | None:
        now = self._now()
        row = await self._session.execute(
            select(AdminSession, Admin)
            .join(Admin, Admin.id == AdminSession.admin_id)
            .where(
                AdminSession.token_hash == hash_token(token),
                AdminSession.expires_at > now,
                AdminSession.last_seen_at > now - IDLE_TIMEOUT,
                Admin.is_active,
            )
        )
        found = row.one_or_none()
        if found is None:
            return None
        admin_session, admin = found
        if now - admin_session.last_seen_at >= _TOUCH_INTERVAL:
            admin_session.last_seen_at = now
            await self._session.commit()
        return admin

    async def logout(self, token: str, admin: Admin, *, ip: str) -> None:
        await self._session.execute(
            delete(AdminSession).where(AdminSession.token_hash == hash_token(token))
        )
        audit.record(self._session, "logout", admin=admin, ip=ip)
        await self._session.commit()


async def disable(session: AsyncSession, admin_id: uuid.UUID) -> None:
    """管理者を無効にし、ログイン中のセッションもすべて切る（呼び出し側でコミットする）."""
    admin = await session.get_one(Admin, admin_id)
    admin.is_active = False
    await session.execute(delete(AdminSession).where(AdminSession.admin_id == admin_id))
