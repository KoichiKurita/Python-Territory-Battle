"""ゲームサーバーのエントリーポイント."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from sqlalchemy import text

from game_server.admin.router import router as admin_router
from game_server.auth.router import router as auth_router
from game_server.config import Settings, get_settings
from game_server.db.cache import create_redis
from game_server.db.engine import create_db_engine, create_sessionmaker
from game_server.masterdata.router import router as master_router
from game_server.matches.recorder import MatchRecorder
from game_server.ranking.leaderboard import Leaderboard
from game_server.ranking.ratings import RatingReader
from game_server.ranking.router import router as ranking_router
from game_server.ratelimit.limiter import RateLimiter
from game_server.replays.router import router as replay_router
from game_server.session.lobby import Lobby
from game_server.session.router import router as session_router


def create_app(settings: Settings | None = None, lobby: Lobby | None = None) -> FastAPI:
    """アプリケーションを生成する. テストでは任意の設定・ロビーを注入できる."""
    app_settings = settings or get_settings()
    engine = create_db_engine(app_settings)
    sessionmaker = create_sessionmaker(engine)
    redis = create_redis(app_settings)
    leaderboard = Leaderboard(redis)
    app_lobby = lobby or Lobby(
        bot_fill_seconds=app_settings.bot_fill_seconds,
        rating_of=RatingReader(sessionmaker),
        on_finish=MatchRecorder(sessionmaker, leaderboard=leaderboard),
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await app_lobby.shutdown()  # 停止時に進行中の試合を止める
        await redis.aclose()
        await engine.dispose()

    # 本番ではAPI仕様を公開しない（攻撃面を減らす）
    app = FastAPI(
        title="Territory Battle Game Server",
        version="0.2.0",
        docs_url=None if app_settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if app_settings.is_production else "/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = app_settings
    app.state.lobby = app_lobby
    app.state.sessionmaker = sessionmaker
    app.state.leaderboard = leaderboard
    app.state.rate_limiter = RateLimiter(redis, enabled=app_settings.rate_limit_enabled)
    app.include_router(auth_router)
    app.include_router(session_router)
    app.include_router(ranking_router)
    app.include_router(replay_router)
    app.include_router(master_router)
    app.include_router(admin_router)

    @app.get("/health")
    async def health() -> dict[str, str]:
        """死活監視用のヘルスチェック."""
        return {"status": "ok"}

    @app.get("/health/ready")
    async def ready(response: Response) -> dict[str, str]:
        """DBとRedisに接続できるかを確認する（デプロイ後の確認・監視用）."""
        checks = {"database": "ok", "redis": "ok"}
        try:
            async with asyncio.timeout(2), engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        except Exception:
            checks["database"] = "unavailable"
        try:
            async with asyncio.timeout(2):
                await redis.ping()
        except Exception:
            checks["redis"] = "unavailable"
        if "unavailable" in checks.values():
            response.status_code = 503
        return checks

    return app


app = create_app()
