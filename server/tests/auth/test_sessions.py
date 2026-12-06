from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from game_server.auth.sessions import IssuedRefreshToken, SessionStore, hash_token
from game_server.db.models import RefreshToken, User

pytestmark = pytest.mark.anyio

Sessionmaker = async_sessionmaker[AsyncSession]
TTL = timedelta(days=30)


async def new_user_with_token(sm: Sessionmaker) -> tuple[User, str]:
    async with sm() as session:
        store = SessionStore(session, ttl=TTL)
        user = await store.register_guest("Ko1")
        issued = await store.issue(user.id)
        await store.commit()
    return user, issued.token


async def rotate(
    sm: Sessionmaker, token: str, *, now: datetime | None = None
) -> tuple[User, IssuedRefreshToken] | None:
    async with sm() as session:
        if now is None:
            store = SessionStore(session, ttl=TTL)
        else:
            fixed: datetime = now
            store = SessionStore(session, ttl=TTL, now=lambda: fixed)
        result = await store.rotate(token)
        await store.commit()
    return result


async def test_rotation_returns_same_user_and_new_token(db_sessionmaker: Sessionmaker) -> None:
    user, token = await new_user_with_token(db_sessionmaker)
    result = await rotate(db_sessionmaker, token)
    assert result is not None
    rotated_user, issued = result
    assert rotated_user.id == user.id
    assert issued.token != token


async def test_reusing_rotated_token_revokes_all_tokens(db_sessionmaker: Sessionmaker) -> None:
    _, token = await new_user_with_token(db_sessionmaker)
    result = await rotate(db_sessionmaker, token)
    assert result is not None
    _, newer = result

    assert await rotate(db_sessionmaker, token) is None  # 使用済みのトークンを再利用
    assert await rotate(db_sessionmaker, newer.token) is None  # 正規の新しいトークンも失効する


async def test_expired_token_is_rejected(db_sessionmaker: Sessionmaker) -> None:
    _, token = await new_user_with_token(db_sessionmaker)
    later = datetime.now(UTC) + TTL + timedelta(seconds=1)
    assert await rotate(db_sessionmaker, token, now=later) is None


async def test_revoked_token_is_rejected(db_sessionmaker: Sessionmaker) -> None:
    _, token = await new_user_with_token(db_sessionmaker)
    async with db_sessionmaker() as session:
        store = SessionStore(session, ttl=TTL)
        await store.revoke(token)
        await store.commit()
    assert await rotate(db_sessionmaker, token) is None


async def test_unknown_token_is_rejected(db_sessionmaker: Sessionmaker) -> None:
    assert await rotate(db_sessionmaker, "unknown-token") is None


async def test_only_hash_is_stored(db_sessionmaker: Sessionmaker) -> None:
    _, token = await new_user_with_token(db_sessionmaker)
    async with db_sessionmaker() as session:
        stored = await session.scalar(select(RefreshToken.token_hash))
    assert stored == hash_token(token)
    assert stored != token


async def test_update_nickname(db_sessionmaker: Sessionmaker) -> None:
    user, _ = await new_user_with_token(db_sessionmaker)
    async with db_sessionmaker() as session:
        store = SessionStore(session, ttl=TTL)
        updated = await store.update_nickname(user.id, "new")
        await store.commit()
    assert updated is not None
    assert updated.nickname == "new"
