"""マッチングとルームの管理（単一プロセスのメモリ上で管理する. ADR-0003 / ADR-0009）."""

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import partial
from typing import Literal

from game_server.domain import GameConfig, GameResult, PlayerId
from game_server.ranking.elo import INITIAL_RATING
from game_server.session.matchmaking import MatchmakingPolicy, Ticket, find_pair
from game_server.session.room import OnFinish, Participant, Room

logger = logging.getLogger(__name__)

MatchMode = Literal["quick", "bot"]
type RatingOf = Callable[[PlayerId], Awaitable[int]]

RECHECK_SECONDS = 0.25  # 許容するレート差は時間とともに広がるため、定期的に探し直す


class SupersededError(Exception):
    """待っている間に、同じプレイヤーが別の接続で参加した."""


@dataclass(frozen=True, slots=True)
class _Waiting:
    ticket: Ticket
    participant: Participant
    room: asyncio.Future[Room]


async def _initial_rating(_: PlayerId) -> int:
    return INITIAL_RATING


class Lobby:
    def __init__(
        self,
        *,
        config: GameConfig | None = None,
        bot_fill_seconds: float = 5.0,
        policy: MatchmakingPolicy | None = None,
        rating_of: RatingOf = _initial_rating,
        on_finish: OnFinish | None = None,
    ) -> None:
        self._config = config
        self._bot_fill_seconds = bot_fill_seconds
        self._policy = policy or MatchmakingPolicy()
        self._rating_of = rating_of
        self._on_finish = on_finish
        self._waiting: dict[PlayerId, _Waiting] = {}  # 1人につき1件だけ
        self._tasks: set[asyncio.Task[GameResult]] = set()
        self._active: dict[PlayerId, Room] = {}  # 試合中の人間のプレイヤー → ルーム

    @property
    def active_rooms(self) -> int:
        return len(self._tasks)

    async def find_match(self, participant: Participant, mode: MatchMode) -> Room:
        """対戦相手を見つけてルームを作る. quick で相手が来なければBotと対戦する."""
        rating = await self._rating_of(participant.player_id) if mode == "quick" else 0

        # 1人が同時に参加できる試合は1つだけ. 試合中ならそのルームに戻す
        if (room := self.resume(participant)) is not None:
            return room
        # 別の接続で待っていたら、そちらを取り消して新しい接続を優先する
        if (old := self._waiting.pop(participant.player_id, None)) is not None:
            old.room.cancel()
        if mode == "bot":
            return self._create_room([participant, _new_bot()])
        return await self._wait_for_opponent(participant, rating)

    async def _wait_for_opponent(self, participant: Participant, rating: int) -> Room:
        loop = asyncio.get_running_loop()
        now = loop.time()
        deadline = now + self._bot_fill_seconds
        me = _Waiting(Ticket(participant.player_id, rating, now), participant, loop.create_future())
        self._waiting[participant.player_id] = me
        try:
            while True:
                self._pair_up(loop.time())
                remaining = deadline - loop.time()
                if me.room.done() or remaining <= 0:
                    break
                await asyncio.wait([me.room], timeout=min(RECHECK_SECONDS, remaining))
        finally:
            if self._waiting.get(participant.player_id) is me:
                del self._waiting[participant.player_id]

        if me.room.cancelled():
            raise SupersededError
        if me.room.done():
            return me.room.result()
        return self._create_room([participant, _new_bot()])

    def _pair_up(self, now: float) -> None:
        """今の待ち行列から、組める相手をすべて組ませる."""
        while pair := find_pair([w.ticket for w in self._waiting.values()], now, self._policy):
            first, second = (self._waiting.pop(t.player_id) for t in pair)
            room = self._create_room([first.participant, second.participant])
            first.room.set_result(room)
            second.room.set_result(room)

    def resume(self, participant: Participant) -> Room | None:
        """試合中のルームに復帰する. 参加中の試合がなければ None."""
        room = self._active.get(participant.player_id)
        if room is None or participant.connection is None:
            return None
        return room if room.reconnect(participant.player_id, participant.connection) else None

    async def shutdown(self) -> None:
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def _create_room(self, participants: list[Participant]) -> Room:
        room = Room(uuid.uuid4().hex, participants, self._config, on_finish=self._on_finish)
        for p in participants:
            if not p.is_bot:
                self._active[p.player_id] = room
        task = asyncio.create_task(room.run(), name=f"room-{room.room_id}")
        self._tasks.add(task)
        task.add_done_callback(partial(self._on_room_done, room))
        return room

    def _on_room_done(self, room: Room, task: asyncio.Task[GameResult]) -> None:
        self._tasks.discard(task)
        for p in room.participants:
            if self._active.get(p.player_id) is room:
                del self._active[p.player_id]
        if not task.cancelled() and (exc := task.exception()) is not None:
            logger.error("ルームが異常終了しました: %s", task.get_name(), exc_info=exc)


def _new_bot() -> Participant:
    return Participant(PlayerId(f"bot-{uuid.uuid4().hex[:8]}"), "Bot")
