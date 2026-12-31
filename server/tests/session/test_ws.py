from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi import WebSocketDisconnect
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketTestSession

from game_server.config import Settings
from game_server.domain import GameConfig
from game_server.main import create_app
from game_server.session.lobby import Lobby

# ゲストログインでユーザーをDBに登録するため、テスト用DBを使う
pytestmark = pytest.mark.usefixtures("db_env")

# 5×5・毎ティック移動・50Hz×1秒（1秒で終わる試合）
FAST = GameConfig(width=5, height=5, tick_rate=50, move_interval_ticks=1, duration_seconds=1)

LONG = GameConfig(width=5, height=5, tick_rate=50, move_interval_ticks=1, duration_seconds=10)


@contextmanager
def make_client(bot_fill_seconds: float = 0.1, config: GameConfig = FAST) -> Iterator[TestClient]:
    lobby = Lobby(config=config, bot_fill_seconds=bot_fill_seconds)
    with TestClient(create_app(Settings(_env_file=None), lobby=lobby)) as client:
        yield client


def guest_token(client: TestClient, nickname: str = "Ko1") -> str:
    res = client.post("/api/auth/guest", json={"nickname": nickname})
    return str(res.json()["access_token"])


def join(ws: WebSocketTestSession, token: str, mode: str) -> None:
    ws.send_json({"type": "auth", "token": token})
    ws.send_json({"type": "join", "mode": mode})


def receive_until(ws: WebSocketTestSession, message_type: str) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    for _ in range(500):
        message = ws.receive_json()
        messages.append(message)
        if message["type"] == message_type:
            return messages
    raise AssertionError(f"{message_type} が届きませんでした")


def test_bot_match_plays_to_the_end() -> None:
    with make_client() as client, client.websocket_connect("/ws/play") as ws:
        join(ws, guest_token(client), "bot")
        started = ws.receive_json()
        assert started["type"] == "match_started"
        assert [p["is_bot"] for p in started["players"]] == [False, True]

        ws.send_json({"type": "input", "seq": 0, "direction": "down"})
        messages = receive_until(ws, "match_ended")
        assert any(m["type"] == "state" and m["last_seq"] == 0 for m in messages)
        assert len(messages[-1]["scores"]) == 2


def test_quick_mode_matches_two_waiting_players() -> None:
    with make_client(bot_fill_seconds=5.0) as client:
        token1, token2 = guest_token(client, "p1"), guest_token(client, "p2")
        with (
            client.websocket_connect("/ws/play") as ws1,
            client.websocket_connect("/ws/play") as ws2,
        ):
            join(ws1, token1, "quick")
            join(ws2, token2, "quick")
            started1, started2 = ws1.receive_json(), ws2.receive_json()
            assert started1["room_id"] == started2["room_id"]
            assert [p["is_bot"] for p in started1["players"]] == [False, False]
            assert {started1["you"], started2["you"]} == {1, 2}


def test_quick_mode_falls_back_to_bot_when_alone() -> None:
    with make_client(bot_fill_seconds=0.1) as client, client.websocket_connect("/ws/play") as ws:
        join(ws, guest_token(client), "quick")
        started = ws.receive_json()
        assert [p["is_bot"] for p in started["players"]] == [False, True]


@pytest.mark.parametrize(
    "first_message",
    [
        {"type": "auth", "token": "broken"},  # 不正なトークン
        {"type": "join", "mode": "bot"},  # auth より先に join
    ],
)
def test_unauthorized_connection_is_closed_with_4401(first_message: dict[str, str]) -> None:
    with make_client() as client, client.websocket_connect("/ws/play") as ws:
        ws.send_json(first_message)
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4401


def test_invalid_message_returns_error() -> None:
    with make_client() as client, client.websocket_connect("/ws/play") as ws:
        join(ws, guest_token(client), "bot")
        ws.receive_json()  # match_started
        ws.send_text("garbage")
        messages = receive_until(ws, "error")
        assert messages[-1]["code"] == "invalid_message"


@pytest.mark.parametrize("mode", ["resume", "bot"])
def test_player_returns_to_the_same_room(mode: str) -> None:
    with make_client(config=LONG) as client:
        token = guest_token(client)
        with client.websocket_connect("/ws/play") as ws:
            join(ws, token, "bot")
            room_id = ws.receive_json()["room_id"]
        with client.websocket_connect("/ws/play") as ws:
            join(ws, token, mode)
            resumed = ws.receive_json()
            assert resumed["type"] == "match_started"
            assert resumed["room_id"] == room_id


def test_resume_without_active_match_is_closed_with_4404() -> None:
    with make_client() as client, client.websocket_connect("/ws/play") as ws:
        join(ws, guest_token(client), "resume")
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4404
