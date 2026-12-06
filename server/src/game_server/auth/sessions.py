"""リフレッシュトークン（長期ログイン）の発行・ローテーション・失効."""

import hashlib
import secrets
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from game_server.db.models import RefreshToken, User


def _utcnow() -> datetime:
    return datetime.now(UTC)


def hash_token(token: str) -> str:
    """DBにはハッシュだけを保存する（DBが漏れてもトークンとして使えない）."""
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class IssuedRefreshToken:
    token: str
    expires_at: datetime


class SessionStore:
    def __init__(
        self,
        session: AsyncSession,
        *,
        ttl: timedelta,
        now: Callable[[], datetime] = _utcnow,
    ) -> None:
        self._session = session
        self._ttl = ttl
        self._now = now  # テストで時計を差し替えられるようにする

    async def register_guest(self, nickname: str) -> User:
        user = User(id=uuid.uuid4(), nickname=nickname)
        self._session.add(user)
        await self._session.flush()
        return user

    async def issue(self, user_id: uuid.UUID) -> IssuedRefreshToken:
        token = secrets.token_urlsafe(32)
        expires_at = self._now() + self._ttl
        self._session.add(
            RefreshToken(
                id=uuid.uuid4(),
                user_id=user_id,
                token_hash=hash_token(token),
                expires_at=expires_at,
            )
        )
        await self._session.flush()
        return IssuedRefreshToken(token, expires_at)

    async def rotate(self, token: str) -> tuple[User, IssuedRefreshToken] | None:
        """使い捨てで新しいトークンと交換する. 交換できなければ None.

        使用済みのトークンが再び使われたら、盗まれた可能性があるため、
        そのユーザーのトークンをすべて失効させる（呼び出し側でコミットすること）.
        """
        now = self._now()
        record = await self._session.scalar(
            select(RefreshToken)
            .where(RefreshToken.token_hash == hash_token(token))
            .with_for_update()
        )
        if record is None:
            return None
        if record.revoked_at is not None:
            await self._revoke_all(record.user_id, now)
            return None
        if record.expires_at <= now:
            return None
        user = await self._session.get(User, record.user_id)
        if user is None:
            return None
        record.revoked_at = now
        return user, await self.issue(user.id)

    async def revoke(self, token: str) -> None:
        await self._session.execute(
            update(RefreshToken)
            .where(RefreshToken.token_hash == hash_token(token), RefreshToken.revoked_at.is_(None))
            .values(revoked_at=self._now())
        )

    async def update_nickname(self, user_id: uuid.UUID, nickname: str) -> User | None:
        user = await self._session.get(User, user_id)
        if user is None:
            return None
        user.nickname = nickname
        await self._session.flush()
        return user

    async def commit(self) -> None:
        await self._session.commit()

    async def _revoke_all(self, user_id: uuid.UUID, now: datetime) -> None:
        await self._session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
