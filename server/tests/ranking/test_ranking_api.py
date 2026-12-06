import uuid
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from fakeredis import FakeRedis, FakeServer
from fastapi.testclient import TestClient
from redis.asyncio import Redis

from game_server.config import Settings
from game_server.main import create_app
from game_server.ranking.leaderboard import NICKNAME_KEY, RATING_KEY, Leaderboard
from game_server.session.lobby import Lobby

# ゲストログインでユーザーをDBに登録するため、テスト用DBを使う
pytestmark = pytest.mark.usefixtures("db_env")


@contextmanager
def make_client(leaderboard: Leaderboard) -> Iterator[TestClient]:
    app = create_app(Settings(_env_file=None), lobby=Lobby())
    app.state.leaderboard = leaderboard
    with TestClient(app) as client:
        yield client


def fake_leaderboard(server: FakeServer) -> Leaderboard:
    from fakeredis import FakeAsyncRedis

    return Leaderboard(FakeAsyncRedis(server=server, decode_responses=True))


def seed(server: FakeServer, entries: dict[uuid.UUID, tuple[str, int]]) -> None:
    """同期クライアントで同じ（偽の）Redisサーバーにデータを入れる."""
    redis = FakeRedis(server=server, decode_responses=True)
    redis.zadd(RATING_KEY, {str(uid): rating for uid, (_, rating) in entries.items()})
    redis.hset(NICKNAME_KEY, mapping={str(uid): name for uid, (name, _) in entries.items()})


def test_rankings_returns_top_entries_with_cache_header() -> None:
    server = FakeServer()
    seed(server, {uuid.uuid4(): ("A", 1500), uuid.uuid4(): ("B", 1700), uuid.uuid4(): ("C", 1600)})
    with make_client(fake_leaderboard(server)) as client:
        res = client.get("/api/rankings", params={"limit": 2})
    assert res.status_code == 200
    assert [(e["rank"], e["nickname"]) for e in res.json()["entries"]] == [(1, "B"), (2, "C")]
    assert res.headers["Cache-Control"] == "public, max-age=5"


def test_limit_is_validated() -> None:
    with make_client(fake_leaderboard(FakeServer())) as client:
        assert client.get("/api/rankings", params={"limit": 0}).status_code == 422
        assert client.get("/api/rankings", params={"limit": 101}).status_code == 422


def test_my_ranking_requires_auth() -> None:
    with make_client(fake_leaderboard(FakeServer())) as client:
        assert client.get("/api/rankings/me").status_code == 401


def test_my_ranking_returns_entry_or_null() -> None:
    server = FakeServer()
    with make_client(fake_leaderboard(server)) as client:
        login = client.post("/api/auth/guest", json={"nickname": "Ko1"}).json()
        headers = {"Authorization": f"Bearer {login['access_token']}"}

        assert client.get("/api/rankings/me", headers=headers).json() == {"entry": None}

        seed(server, {uuid.UUID(login["user"]["id"]): ("Ko1", 1520), uuid.uuid4(): ("X", 1600)})
        res = client.get("/api/rankings/me", headers=headers)
    assert res.json()["entry"]["rank"] == 2
    assert res.headers["Cache-Control"] == "no-store"


def test_returns_503_when_redis_is_down() -> None:
    broken = Leaderboard(
        Redis.from_url("redis://127.0.0.1:1/0", decode_responses=True, socket_connect_timeout=0.2)
    )
    with make_client(broken) as client:
        assert client.get("/api/rankings").status_code == 503
