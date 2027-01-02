"""DBを使うテストの共通設定.

PostgreSQL（make up）に接続できない場合はスキップする. CI（REQUIRE_DB=1）ではスキップせず失敗させる.
"""

import asyncio
import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import asyncpg
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

SERVER_DIR = Path(__file__).resolve().parents[1]
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://game:change-me@localhost:5432/territory_test",
)
TRUNCATE_ALL = (
    "TRUNCATE refresh_tokens, match_replays, match_players, matches, users,"
    " admin_sessions, admin_audit_logs, admins"
)


@pytest.fixture(autouse=True)
def _disable_rate_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    """テストでは短時間に何度もログインするため、既定では無効にする."""
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")


async def _ensure_database(url: str) -> None:
    """テスト用のデータベースがなければ作る."""
    u = make_url(url)
    conn = await asyncpg.connect(
        user=u.username,
        password=u.password,
        host=u.host,
        port=u.port,
        database="postgres",
        timeout=3,
    )
    try:
        exists = await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", u.database)
        if not exists:
            await conn.execute(f'CREATE DATABASE "{u.database}"')
    finally:
        await conn.close()


async def _truncate(url: str) -> None:
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        await conn.execute(text(TRUNCATE_ALL))
    await engine.dispose()


@pytest.fixture(scope="session")
def database_url() -> str:
    try:
        asyncio.run(_ensure_database(TEST_DATABASE_URL))
    except (OSError, asyncpg.PostgresError) as e:
        if os.environ.get("REQUIRE_DB"):
            raise
        reason = "PostgreSQLに接続できないためスキップします（make up で起動してください）"
        pytest.skip(f"{reason}: {e}")

    config = Config(str(SERVER_DIR / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    # マイグレーションが往復できること（downgradeで元に戻せること）も毎回確かめる
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    return TEST_DATABASE_URL


@pytest.fixture
async def db_sessionmaker(database_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(database_url)
    try:
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        async with engine.begin() as conn:
            await conn.execute(text(TRUNCATE_ALL))
        await engine.dispose()


@pytest.fixture
def db_env(database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """アプリの DATABASE_URL をテスト用DBに向け、テスト後にデータを消す."""
    monkeypatch.setenv("DATABASE_URL", database_url)
    yield
    asyncio.run(_truncate(database_url))
