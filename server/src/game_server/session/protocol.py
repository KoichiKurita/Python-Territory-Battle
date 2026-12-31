"""WebSocketでやり取りするメッセージ（JSON）の定義. 仕様: docs/protocol.md."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from game_server.domain import Direction

DirectionName = Literal["up", "down", "left", "right"]

_TO_DIRECTION: dict[DirectionName, Direction] = {
    "up": Direction.UP,
    "down": Direction.DOWN,
    "left": Direction.LEFT,
    "right": Direction.RIGHT,
}
_FROM_DIRECTION: dict[Direction, DirectionName] = {
    Direction.UP: "up",
    Direction.DOWN: "down",
    Direction.LEFT: "left",
    Direction.RIGHT: "right",
}


def to_direction(name: DirectionName) -> Direction:
    return _TO_DIRECTION[name]


def from_direction(direction: Direction) -> DirectionName:
    return _FROM_DIRECTION[direction]


class _Message(BaseModel):
    # 未定義のフィールドは拒否する（想定外の入力を受け付けない）
    model_config = ConfigDict(frozen=True, extra="forbid")


# ---- クライアント → サーバー ----
class AuthMessage(_Message):
    type: Literal["auth"]
    token: str = Field(min_length=1, max_length=4096)


class JoinMessage(_Message):
    type: Literal["join"]
    mode: Literal["quick", "bot", "resume"] = "quick"


class InputMessage(_Message):
    type: Literal["input"]
    seq: int = Field(ge=0, le=2**53)  # JavaScriptで安全に扱える整数の範囲
    direction: DirectionName


ClientMessage = Annotated[AuthMessage | JoinMessage | InputMessage, Field(discriminator="type")]
client_message_adapter: TypeAdapter[AuthMessage | JoinMessage | InputMessage] = TypeAdapter(
    ClientMessage
)


# ---- サーバー → クライアント ----
class PlayerInfo(_Message):
    index: int  # cells で使うプレイヤー番号（1始まり）
    player_id: str
    nickname: str
    is_bot: bool


class MatchStartedMessage(_Message):
    type: Literal["match_started"] = "match_started"
    room_id: str
    you: int
    width: int
    height: int
    tick_rate: int
    duration_ticks: int
    tick: int  # 途中から復帰したときは0より大きい
    players: list[PlayerInfo]
    cells: list[int]  # 盤面全体. 0=空き, 1以上=プレイヤー番号


class PlayerPosition(_Message):
    index: int
    x: int
    y: int
    direction: DirectionName


class StateMessage(_Message):
    type: Literal["state"] = "state"
    tick: int
    players: list[PlayerPosition]
    changed: list[tuple[int, int]]  # 色が変わったマスだけ: (マス番号, 所有者番号)
    last_seq: int  # サーバーが処理した自分の最後の入力番号. 未入力なら -1


class MatchEndedMessage(_Message):
    type: Literal["match_ended"] = "match_ended"
    scores: list[int]  # プレイヤー番号順
    winner: int | None  # 引き分けは None


class ErrorMessage(_Message):
    type: Literal["error"] = "error"
    code: str
    message: str


ServerMessage = MatchStartedMessage | StateMessage | MatchEndedMessage | ErrorMessage
