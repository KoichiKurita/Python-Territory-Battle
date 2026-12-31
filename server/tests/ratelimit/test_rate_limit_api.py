import pytest
from fakeredis import FakeAsyncRedis, FakeServer
from fastapi.testclient import TestClient

from game_server.auth.router import GUEST_RULE, REFRESH_RULE
from game_server.config import Settings
from game_server.main import create_app
from game_server.ratelimit.limiter import RateLimiter
from game_server.session.lobby import Lobby


def test_guest_login_is_limited_per_client(db_env: None) -> None:
    app = create_app(Settings(_env_file=None), lobby=Lobby())
    app.state.rate_limiter = RateLimiter(FakeAsyncRedis(server=FakeServer()))
    with TestClient(app) as client:
        for _ in range(GUEST_RULE.capacity):
            assert client.post("/api/auth/guest", json={"nickname": "Ko1"}).status_code == 201
        res = client.post("/api/auth/guest", json={"nickname": "Ko1"})
        assert res.status_code == 429
        assert int(res.headers["Retry-After"]) >= 1
        # ゲスト発行が上限に達しても、ログイン済みのユーザーは遊び続けられる
        assert client.post("/api/auth/refresh").status_code == 200


def test_refresh_is_limited() -> None:
    app = create_app(Settings(_env_file=None), lobby=Lobby())
    app.state.rate_limiter = RateLimiter(FakeAsyncRedis(server=FakeServer()))
    with TestClient(app) as client:
        codes = [
            client.post("/api/auth/refresh").status_code for _ in range(REFRESH_RULE.capacity + 5)
        ]
    assert codes[: REFRESH_RULE.capacity] == [401] * REFRESH_RULE.capacity
    assert 429 in codes


def test_enabled_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RATE_LIMIT_ENABLED")
    assert Settings(_env_file=None).rate_limit_enabled
