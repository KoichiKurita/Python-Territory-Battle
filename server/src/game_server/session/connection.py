"""Room から見た送信口（Connection）の WebSocket 実装."""

import asyncio
import contextlib
from typing import Protocol

from fastapi import WebSocketDisconnect

from game_server.session.protocol import ServerMessage


class WebSocketLike(Protocol):
    async def send_text(self, data: str) -> None: ...

    async def close(self, code: int = 1000, reason: str | None = None) -> None: ...


class WebSocketConnection:
    """送信をキューに積み、別タスク（run_writer）で順番に送る.

    受信の遅いクライアントのせいでゲームの進行が止まらないようにするための仕組み.
    キューがあふれたら、差分配信の整合性が保てないため切断する.
    """

    def __init__(self, websocket: WebSocketLike, *, max_queue: int = 64) -> None:
        self._ws = websocket
        self._queue: asyncio.Queue[ServerMessage | None] = asyncio.Queue(maxsize=max_queue)
        self._close_reason: tuple[int, str] | None = None

    @property
    def is_closing(self) -> bool:
        return self._close_reason is not None

    def send(self, message: ServerMessage) -> None:
        if self.is_closing:
            return
        try:
            self._queue.put_nowait(message)
        except asyncio.QueueFull:
            self.close(1013, "client too slow")

    def close(self, code: int, reason: str) -> None:
        if self.is_closing:
            return
        self._close_reason = (code, reason)
        if self._queue.full():
            # 送りきれない分は捨てて、切断の合図（None）を確実に積む
            while not self._queue.empty():
                self._queue.get_nowait()
        self._queue.put_nowait(None)

    async def run_writer(self) -> None:
        # 相手がすでに切断している場合の送信エラーは無視する
        with contextlib.suppress(WebSocketDisconnect, RuntimeError, OSError):
            while (message := await self._queue.get()) is not None:
                await self._ws.send_text(message.model_dump_json())
            code, reason = self._close_reason or (1000, "")
            await self._ws.close(code=code, reason=reason)
