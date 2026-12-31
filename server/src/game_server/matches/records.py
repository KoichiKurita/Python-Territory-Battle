"""試合結果を保存用のデータに変換する（DBに依存しない）."""

import uuid
from dataclasses import dataclass

from game_server.domain import GameResult
from game_server.replays.log import InputLog
from game_server.session.room import Room


@dataclass(frozen=True, slots=True)
class PlayerRecord:
    slot: int
    user_id: uuid.UUID | None  # Bot は None
    nickname: str
    is_bot: bool
    score: int


@dataclass(frozen=True, slots=True)
class MatchRecord:
    match_id: uuid.UUID
    width: int
    height: int
    duration_ticks: int
    winner_slot: int | None
    players: tuple[PlayerRecord, ...]
    input_log: InputLog | None = None


def build_record(room: Room, result: GameResult) -> MatchRecord:
    """ルームと結果から保存用データを作る. スロット番号はプレイヤー番号と同じ."""
    config = room.state.config
    slots = {p.player_id: slot for slot, p in enumerate(room.participants, start=1)}
    players = tuple(
        PlayerRecord(
            slot=slots[p.player_id],
            user_id=None if p.is_bot else uuid.UUID(p.player_id),
            nickname=p.nickname,
            is_bot=p.is_bot,
            score=result.scores[p.player_id],
        )
        for p in room.participants
    )
    return MatchRecord(
        match_id=uuid.UUID(room.room_id),
        width=config.width,
        height=config.height,
        duration_ticks=config.duration_ticks,
        winner_slot=None if result.winner is None else slots[result.winner],
        players=players,
        input_log=room.input_log,
    )
