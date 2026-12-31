"""1試合分のゲームセッション.

ネットワークからは切り離し、Connection インターフェース越しにメッセージを送る.
入力の検証（シーケンス番号・レート制限）、ティックの進行、差分配信を担当する.
"""

import asyncio
import time
from collections import deque
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Protocol

from game_server.bot import choose_direction
from game_server.domain import (
    Direction,
    GameConfig,
    GameResult,
    GameState,
    PlayerId,
    judge,
    new_game,
    step,
)
from game_server.replays.log import InputEvent, InputLog
from game_server.session.protocol import (
    InputMessage,
    MatchEndedMessage,
    MatchStartedMessage,
    PlayerInfo,
    PlayerPosition,
    ServerMessage,
    StateMessage,
    from_direction,
    to_direction,
)


class Connection(Protocol):
    """クライアントへの送信口. send はブロックしない（実装側でキューに積む）."""

    def send(self, message: ServerMessage) -> None: ...

    def close(self, code: int, reason: str) -> None: ...


@dataclass(frozen=True, slots=True)
class Participant:
    player_id: PlayerId
    nickname: str
    connection: Connection | None = None  # None ならBot

    @property
    def is_bot(self) -> bool:
        return self.connection is None


CLOSE_REPLACED = 4409  # 同じプレイヤーが別の接続で復帰した

type OnFinish = Callable[[Room, GameResult], Awaitable[None]]


class Room:
    def __init__(
        self,
        room_id: str,
        participants: Sequence[Participant],
        config: GameConfig | None = None,
        *,
        max_inputs_per_second: int = 15,
        on_finish: OnFinish | None = None,
        now: Callable[[], float] = time.monotonic,
    ) -> None:
        self.room_id = room_id
        self._participants = {p.player_id: p for p in participants}
        self._index = {p.player_id: i for i, p in enumerate(participants, start=1)}
        self._state = new_game([p.player_id for p in participants], config)
        self._bot_controlled = {p.player_id for p in participants if p.is_bot}
        self._pending: dict[PlayerId, Direction] = {}
        self._last_seq: dict[PlayerId, int] = {}
        self._input_times: dict[PlayerId, deque[float]] = {
            p.player_id: deque() for p in participants
        }
        self._events: list[InputEvent] = []  # リプレイ用の入力ログ
        self._max_inputs_per_second = max_inputs_per_second
        self._on_finish = on_finish
        self._now = now  # テストで時計を差し替えられるようにする

    @property
    def state(self) -> GameState:
        return self._state

    @property
    def is_finished(self) -> bool:
        return self._state.is_finished

    @property
    def participants(self) -> tuple[Participant, ...]:
        """参加者（並び順＝プレイヤー番号の順）."""
        return tuple(self._participants.values())

    @property
    def input_log(self) -> InputLog:
        """これまでに反映した入力（Botの操作も含む）. これだけで試合を再現できる."""
        return InputLog(self._state.config, len(self._participants), tuple(self._events))

    def is_bot_controlled(self, player_id: PlayerId) -> bool:
        return player_id in self._bot_controlled

    def start(self) -> None:
        """試合開始を通知し、盤面全体のスナップショットを送る."""
        for pid, conn in self._connections():
            conn.send(self._snapshot_for(pid))

    def reconnect(self, player_id: PlayerId, connection: Connection) -> bool:
        """試合中のプレイヤーを新しい接続で復帰させる. 復帰できなければ False."""
        participant = self._participants.get(player_id)
        if self.is_finished or participant is None or participant.is_bot:
            return False
        if participant.connection is not None:
            participant.connection.close(CLOSE_REPLACED, "replaced")
        self._participants[player_id] = replace(participant, connection=connection)
        self._bot_controlled.discard(player_id)
        self._pending.pop(player_id, None)
        self._last_seq.pop(player_id, None)  # 新しい接続の seq は0から始まる
        connection.send(self._snapshot_for(player_id))
        return True

    def _snapshot_for(self, player_id: PlayerId) -> MatchStartedMessage:
        config = self._state.config
        return MatchStartedMessage(
            room_id=self.room_id,
            you=self._index[player_id],
            width=config.width,
            height=config.height,
            tick_rate=config.tick_rate,
            duration_ticks=config.duration_ticks,
            tick=self._state.tick,
            players=[
                PlayerInfo(
                    index=self._index[pid], player_id=pid, nickname=p.nickname, is_bot=p.is_bot
                )
                for pid, p in self._participants.items()
            ],
            cells=[self._owner_index(owner) for owner in self._state.cells],
        )

    def submit_input(self, player_id: PlayerId, message: InputMessage) -> bool:
        """入力を検証して次のティックに反映する. 受け付けたら True."""
        if (
            self.is_finished
            or player_id not in self._participants
            or player_id in self._bot_controlled
        ):
            return False
        if not self._within_rate_limit(player_id):
            return False
        if message.seq <= self._last_seq.get(player_id, -1):
            return False  # 古い入力・再送（リプレイ）
        self._pending[player_id] = to_direction(message.direction)
        self._last_seq[player_id] = message.seq
        return True

    def disconnect(self, player_id: PlayerId, connection: Connection | None = None) -> None:
        """切断したプレイヤーは、復帰するか試合が終わるまでBotが代わりに操作する."""
        participant = self._participants.get(player_id)
        if participant is None:
            return
        if connection is not None and participant.connection is not connection:
            return  # すでに新しい接続で復帰している（古い接続の後始末）
        self._bot_controlled.add(player_id)
        self._pending.pop(player_id, None)

    def advance(self) -> None:
        """1ティック進めて、全員に差分を配信する."""
        if self.is_finished:
            return
        before = self._state
        inputs = dict(self._pending)
        self._pending.clear()
        # Botは移動するティックの直前だけ考える（CPU負荷を抑える）
        if (before.tick + 1) % before.config.move_interval_ticks == 0:
            for pid in self._bot_controlled:
                inputs[pid] = choose_direction(before, pid)

        self._record(before, inputs)
        self._state = step(before, inputs)
        self._broadcast_state(before)
        if self.is_finished:
            self._broadcast_result()

    def _record(self, before: GameState, inputs: Mapping[PlayerId, Direction]) -> None:
        """向きが実際に変わる入力だけを記録する."""
        for p in before.players:
            direction = inputs.get(p.player_id, p.direction)
            if direction is not p.direction:
                self._events.append(
                    InputEvent(before.tick + 1, self._index[p.player_id], direction)
                )

    async def run(self) -> GameResult:
        """試合を最後まで進める. 遅れが積み重ならないよう、目標時刻を基準に待つ."""
        self.start()
        loop = asyncio.get_running_loop()
        interval = 1 / self._state.config.tick_rate
        next_tick_at = loop.time()
        while not self.is_finished:
            next_tick_at += interval
            await asyncio.sleep(max(0.0, next_tick_at - loop.time()))
            self.advance()

        result = judge(self._state)
        if self._on_finish is not None:
            await self._on_finish(self, result)
        for _, conn in self._connections():
            conn.close(1000, "match finished")
        return result

    def _connections(self) -> list[tuple[PlayerId, Connection]]:
        return [
            (pid, p.connection)
            for pid, p in self._participants.items()
            if p.connection is not None and pid not in self._bot_controlled
        ]

    def _owner_index(self, owner: PlayerId | None) -> int:
        return 0 if owner is None else self._index[owner]

    def _within_rate_limit(self, player_id: PlayerId) -> bool:
        now = self._now()
        times = self._input_times[player_id]
        while times and now - times[0] >= 1.0:
            times.popleft()
        if len(times) >= self._max_inputs_per_second:
            return False
        times.append(now)
        return True

    def _broadcast_state(self, before: GameState) -> None:
        after = self._state
        changed = [
            (i, self._owner_index(owner))
            for i, (old, owner) in enumerate(zip(before.cells, after.cells, strict=True))
            if old != owner
        ]
        players = [
            PlayerPosition(
                index=self._index[p.player_id],
                x=p.position.x,
                y=p.position.y,
                direction=from_direction(p.direction),
            )
            for p in after.players
        ]
        for pid, conn in self._connections():
            conn.send(
                StateMessage(
                    tick=after.tick,
                    players=players,
                    changed=changed,
                    last_seq=self._last_seq.get(pid, -1),
                )
            )

    def _broadcast_result(self) -> None:
        result = judge(self._state)
        message = MatchEndedMessage(
            scores=[result.scores[p.player_id] for p in self._state.players],
            winner=None if result.winner is None else self._index[result.winner],
        )
        for _, conn in self._connections():
            conn.send(message)
