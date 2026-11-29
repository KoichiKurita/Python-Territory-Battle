"""DBエンジンとセッションの生成."""

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from game_server.config import Settings


def create_db_engine(settings: Settings) -> AsyncEngine:
    """エンジンを作る. 実際に接続するのは最初にクエリを実行したとき."""
    return create_async_engine(
        str(settings.database_url),
        pool_pre_ping=True,  # 切れた接続を使い回さない
        pool_size=5,
        max_overflow=5,
    )


def create_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)
