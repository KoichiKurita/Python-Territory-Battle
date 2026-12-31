"""リプレイAPIの出力モデル."""

import uuid
from collections.abc import Sequence
from datetime import datetime
from itertools import pairwise

from pydantic import BaseModel

from game_server.domain import GameState, PlayerId
from game_server.replays.log import InputLog, replay_states
from game_server.session.protocol import PlayerPosition, from_direction


class ReplayPlayer(BaseModel):
    index: int
    nickname: str
    is_bot: bool
    score: int


class ReplayFrame(BaseModel):
    """何かが変わったティックだけを持つ. changed は (マス番号, 所有者番号)."""

    tick: int
    players: list[PlayerPosition]
    changed: list[tuple[int, int]]


class ReplayResponse(BaseModel):
    match_id: uuid.UUID
    finished_at: datetime
    width: int
    height: int
    tick_rate: int
    duration_ticks: int
    players: list[ReplayPlayer]
    winner: int | None  # 引き分けは None
    frames: list[ReplayFrame]  # 先頭（tick=0）は初期配置


def build_frames(log: InputLog) -> list[ReplayFrame]:
    """入力ログを再生し、クライアントがそのまま描画できる差分の列にする."""
    states = list(replay_states(log))
    empty: tuple[PlayerId | None, ...] = (None,) * len(states[0].cells)
    frames = [_frame(states[0], empty)]
    frames += [
        _frame(after, before.cells)
        for before, after in pairwise(states)
        if before.players != after.players
    ]
    return frames


def _frame(state: GameState, before_cells: Sequence[PlayerId | None]) -> ReplayFrame:
    return ReplayFrame(
        tick=state.tick,
        players=[
            PlayerPosition(
                index=int(p.player_id),
                x=p.position.x,
                y=p.position.y,
                direction=from_direction(p.direction),
            )
            for p in state.players
        ],
        changed=[
            (i, int(owner))
            for i, (old, owner) in enumerate(zip(before_cells, state.cells, strict=True))
            if old != owner and owner is not None
        ],
    )
