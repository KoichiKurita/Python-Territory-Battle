"""アプリ全体で共有する FastAPI の依存関係."""

from fastapi.requests import HTTPConnection

from game_server.config import Settings


def get_app_settings(conn: HTTPConnection) -> Settings:
    """create_app で注入された設定を返す. HTTP・WebSocketのどちらでも使える."""
    settings = conn.app.state.settings
    if not isinstance(settings, Settings):
        raise RuntimeError("アプリに設定が登録されていません")
    return settings
