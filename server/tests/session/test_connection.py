import json

import pytest

from game_server.session.connection import WebSocketConnection
from game_server.session.protocol import ErrorMessage


class FakeWebSocket:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.closed: tuple[int, str] | None = None

    async def send_text(self, data: str) -> None:
        self.sent.append(data)

    async def close(self, code: int = 1000, reason: str | None = None) -> None:
        self.closed = (code, reason or "")


def error(code: str) -> ErrorMessage:
    return ErrorMessage(code=code, message="test")


@pytest.mark.anyio
async def test_messages_are_sent_in_order_then_closed() -> None:
    ws = FakeWebSocket()
    conn = WebSocketConnection(ws)
    conn.send(error("a"))
    conn.send(error("b"))
    conn.close(1000, "bye")
    await conn.run_writer()
    assert [json.loads(s)["code"] for s in ws.sent] == ["a", "b"]
    assert ws.closed == (1000, "bye")


@pytest.mark.anyio
async def test_slow_client_is_disconnected() -> None:
    ws = FakeWebSocket()
    conn = WebSocketConnection(ws, max_queue=2)
    for i in range(3):
        conn.send(error(str(i)))
    assert conn.is_closing
    await conn.run_writer()
    assert ws.closed == (1013, "client too slow")


@pytest.mark.anyio
async def test_send_after_close_is_ignored() -> None:
    ws = FakeWebSocket()
    conn = WebSocketConnection(ws)
    conn.close(1000, "bye")
    conn.send(error("late"))
    await conn.run_writer()
    assert ws.sent == []
