"""対戦用 WebSocket エンドポイント. 仕様: docs/protocol.md."""

import asyncio
import contextlib
from typing import Annotated

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from game_server.auth.dependencies import get_token_service
from game_server.auth.schemas import AuthUser
from game_server.auth.tokens import InvalidTokenError, TokenService
from game_server.deps import get_lobby
from game_server.domain import PlayerId
from game_server.session.connection import WebSocketConnection
from game_server.session.lobby import Lobby, SupersededError
from game_server.session.protocol import (
    AuthMessage,
    ClientMessage,
    ErrorMessage,
    InputMessage,
    JoinMessage,
    client_message_adapter,
)
from game_server.session.room import CLOSE_REPLACED, Participant, Room

router = APIRouter()

AUTH_TIMEOUT_SECONDS = 5.0
JOIN_TIMEOUT_SECONDS = 30.0
MAX_MESSAGE_CHARS = 8 * 1024
MAX_INVALID_MESSAGES = 20
INVALID_MESSAGE_TEXT = "入力メッセージとして解釈できません"

CLOSE_BAD_REQUEST = 4400
CLOSE_UNAUTHORIZED = 4401
CLOSE_NO_ACTIVE_MATCH = 4404
CLOSE_TIMEOUT = 4408


@router.websocket("/ws/play")
async def play(
    websocket: WebSocket,
    tokens: Annotated[TokenService, Depends(get_token_service)],
    lobby: Annotated[Lobby, Depends(get_lobby)],
) -> None:
    await websocket.accept()
    with contextlib.suppress(WebSocketDisconnect):
        await _play(websocket, tokens, lobby)


async def _play(websocket: WebSocket, tokens: TokenService, lobby: Lobby) -> None:
    user = await _authenticate(websocket, tokens)
    if user is None:
        return
    join = await _expect_join(websocket)
    if join is None:
        return

    conn = WebSocketConnection(websocket)
    writer = asyncio.create_task(conn.run_writer())
    player_id = PlayerId(str(user.id))
    room: Room | None = None
    try:
        participant = Participant(player_id, user.nickname, conn)
        if join.mode == "resume":
            room = lobby.resume(participant)
            if room is None:
                conn.close(CLOSE_NO_ACTIVE_MATCH, "no active match")
                return
        else:
            try:
                room = await lobby.find_match(participant, join.mode)
            except SupersededError:
                conn.close(CLOSE_REPLACED, "replaced")
                return
        await _relay_inputs(websocket, conn, room, player_id)
    finally:
        if room is not None:
            room.disconnect(player_id, conn)  # 試合中なら、復帰するまでBotが操作する
        conn.close(1000, "session ended")
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(writer, timeout=1.0)


async def _authenticate(websocket: WebSocket, tokens: TokenService) -> AuthUser | None:
    try:
        async with asyncio.timeout(AUTH_TIMEOUT_SECONDS):
            message = await _receive(websocket)
    except TimeoutError:
        await websocket.close(code=CLOSE_TIMEOUT, reason="auth timeout")
        return None
    if isinstance(message, AuthMessage):
        with contextlib.suppress(InvalidTokenError):
            return tokens.verify(message.token)
    await websocket.close(code=CLOSE_UNAUTHORIZED, reason="unauthorized")
    return None


async def _expect_join(websocket: WebSocket) -> JoinMessage | None:
    try:
        async with asyncio.timeout(JOIN_TIMEOUT_SECONDS):
            message = await _receive(websocket)
    except TimeoutError:
        await websocket.close(code=CLOSE_TIMEOUT, reason="join timeout")
        return None
    if isinstance(message, JoinMessage):
        return message
    await websocket.close(code=CLOSE_BAD_REQUEST, reason="join required")
    return None


async def _relay_inputs(
    websocket: WebSocket, conn: WebSocketConnection, room: Room, player_id: PlayerId
) -> None:
    invalid = 0
    while True:
        message = await _receive(websocket)
        if isinstance(message, InputMessage):
            if not conn.is_closing:  # 置き換えられた古い接続からの入力は無視する
                room.submit_input(player_id, message)
            continue
        invalid += 1
        conn.send(ErrorMessage(code="invalid_message", message=INVALID_MESSAGE_TEXT))
        if invalid >= MAX_INVALID_MESSAGES:
            conn.close(1008, "too many invalid messages")
            return


async def _receive(websocket: WebSocket) -> ClientMessage | None:
    """1件受信して検証する. 不正な内容なら None を返す."""
    try:
        raw = await websocket.receive_text()
    except KeyError:
        return None  # バイナリフレーム
    if not isinstance(raw, str) or len(raw) > MAX_MESSAGE_CHARS:
        return None
    try:
        return client_message_adapter.validate_json(raw)
    except ValidationError:
        return None
