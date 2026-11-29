"""ゲームサーバーのエントリーポイント."""

from fastapi import FastAPI

app = FastAPI(title="Territory Battle Game Server", version="0.0.1")


@app.get("/health")
async def health() -> dict[str, str]:
    """死活監視用のヘルスチェック."""
    return {"status": "ok"}
