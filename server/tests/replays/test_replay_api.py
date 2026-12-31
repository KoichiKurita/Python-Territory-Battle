import asyncio
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from game_server.config import Settings
from game_server.domain import GameConfig
from game_server.main import create_app
from game_server.matches.recorder import MatchRecorder
from game_server.session.lobby import Lobby

pytestmark = pytest.mark.usefixtures("db_env")

FAST = GameConfig(width=5, height=5, tick_rate=50, move_interval_ticks=1, duration_seconds=1)


@pytest.fixture
def client() -> Iterator[TestClient]:
    lobby = Lobby(config=FAST)
    app = create_app(Settings(_env_file=None), lobby=lobby)
    lobby._on_finish = MatchRecorder(app.state.sessionmaker)
    with TestClient(app) as c:
        yield c


def play_match(client: TestClient) -> tuple[str, list[int]]:
    """Botと1試合遊び、ルームIDとスコアを返す."""
    token = client.post("/api/auth/guest", json={"nickname": "Ko1"}).json()["access_token"]
    room_id = ""
    scores: list[int] = []
    with client.websocket_connect("/ws/play") as ws:
        ws.send_json({"type": "auth", "token": token})
        ws.send_json({"type": "join", "mode": "bot"})
        while not scores:
            message = ws.receive_json()
            if message["type"] == "match_started":
                room_id = message["room_id"]
            elif message["type"] == "match_ended":
                scores = message["scores"]
        ws.receive()  # 結果の保存が終わるとサーバーが閉じる
    return room_id, scores


def test_replay_matches_the_played_match(client: TestClient) -> None:
    room_id, scores = play_match(client)
    res = client.get(f"/api/replays/{room_id}")
    assert res.status_code == 200
    body = res.json()
    assert [p["score"] for p in body["players"]] == scores

    cells = [0] * (body["width"] * body["height"])
    for frame in body["frames"]:
        for index, owner in frame["changed"]:
            cells[index] = owner
    assert [cells.count(1), cells.count(2)] == scores
    assert "max-age" in res.headers["Cache-Control"]


def test_unknown_or_invalid_id(client: TestClient) -> None:
    assert client.get(f"/api/replays/{uuid.uuid4()}").status_code == 404
    assert client.get("/api/replays/not-a-uuid").status_code == 422


def test_replay_of_old_rules_is_gone(client: TestClient, database_url: str) -> None:
    room_id, _ = play_match(client)

    async def mark_as_old() -> None:
        engine = create_async_engine(database_url)
        async with engine.begin() as conn:
            await conn.execute(text("UPDATE match_replays SET rules_version = 0"))
        await engine.dispose()

    asyncio.run(mark_as_old())
    assert client.get(f"/api/replays/{room_id}").status_code == 410
