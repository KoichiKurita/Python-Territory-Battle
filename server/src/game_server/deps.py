"""アプリ全体で共有する FastAPI の依存関係."""

from collections.abc import AsyncIterator

from fastapi.requests import HTTPConnection
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from game_server.config import Settings
from game_server.ranking.leaderboard import Leaderboard
from game_server.session.lobby import Lobby


def get_app_settings(conn: HTTPConnection) -> Settings:
    """create_app で注入された設定を返す. HTTP・WebSocketのどちらでも使える."""
    settings = conn.app.state.settings
    if not isinstance(settings, Settings):
        raise RuntimeError("アプリに設定が登録されていません")
    return settings


def get_lobby(conn: HTTPConnection) -> Lobby:
    lobby = conn.app.state.lobby
    if not isinstance(lobby, Lobby):
        raise RuntimeError("アプリにロビーが登録されていません")
    return lobby


def get_leaderboard(conn: HTTPConnection) -> Leaderboard:
    leaderboard = conn.app.state.leaderboard
    if not isinstance(leaderboard, Leaderboard):
        raise RuntimeError("アプリにランキングが登録されていません")
    return leaderboard


async def get_db_session(conn: HTTPConnection) -> AsyncIterator[AsyncSession]:
    """リクエストごとのDBセッション. コミットは各エンドポイントで明示的に行う."""
    sessionmaker = conn.app.state.sessionmaker
    if not isinstance(sessionmaker, async_sessionmaker):
        raise RuntimeError("アプリにDBセッションが登録されていません")
    async with sessionmaker() as session:
        yield session
