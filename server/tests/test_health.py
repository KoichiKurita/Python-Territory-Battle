from fastapi.testclient import TestClient

from game_server.main import app

client = TestClient(app)


def test_health_returns_ok() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_returns_503_when_dependencies_are_down() -> None:
    from game_server.config import Settings
    from game_server.main import create_app

    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://u:p@127.0.0.1:1/db",
        redis_url="redis://127.0.0.1:1/0",
    )
    res = TestClient(create_app(settings)).get("/health/ready")
    assert res.status_code == 503
    assert res.json() == {"database": "unavailable", "redis": "unavailable"}
