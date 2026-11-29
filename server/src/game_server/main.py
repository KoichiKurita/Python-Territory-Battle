"""ゲームサーバーのエントリーポイント."""

from fastapi import FastAPI

from game_server.auth.router import router as auth_router
from game_server.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """アプリケーションを生成する. テストでは任意の設定を注入できる."""
    settings = settings or get_settings()

    # 本番ではAPI仕様を公開しない（攻撃面を減らす）
    app = FastAPI(
        title="Territory Battle Game Server",
        version="0.1.0",
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
    )
    app.state.settings = settings
    app.include_router(auth_router)

    @app.get("/health")
    async def health() -> dict[str, str]:
        """死活監視用のヘルスチェック."""
        return {"status": "ok"}

    return app


app = create_app()
