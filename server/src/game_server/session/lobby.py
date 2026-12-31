"""マッチングとルームの管理（Phase1：単一プロセスのメモリ上で管理する. ADR-0003）."""

import asyncio
import logging
import uuid
from functools import partial
from typing import Literal

from game_server.domain import GameConfig, GameResult, PlayerId
from game_server.session.room import OnFinish, Participant, Room

logger = logging.getLogger(__name__)

MatchMode = Literal["quick", "bot"]


class Lobby:
    def __init__(
        self,
        *,
        config: GameConfig | None = None,
        bot_fill_seconds: float = 5.0,
        on_finish: OnFinish | None = None,
    ) -> None:
        self._config = config
        self._bot_fill_seconds = bot_fill_seconds
        self._on_finish = on_finish
        self._waiting: tuple[Participant, asyncio.Future[Room]] | None = None
        self._tasks: set[asyncio.Task[GameResult]] = set()
        self._active: dict[PlayerId, Room] = {}  # 試合中の人間のプレイヤー → ルーム

    @property
    def active_rooms(self) -> int:
        return len(self._tasks)

    async def find_match(self, participant: Participant, mode: MatchMode) -> Room:
        """対戦相手を見つけてルームを作る. quick で相手が来なければBotと対戦する."""
        # 1人が同時に参加できる試合は1つだけ. 試合中ならそのルームに戻す
        if (room := self.resume(participant)) is not None:
            return room
        if mode == "bot":
            return self._create_room([participant, _new_bot()])

        waiting = self._waiting
        if (
            waiting is not None
            and not waiting[1].done()
            and waiting[0].player_id != participant.player_id
        ):
            self._waiting = None
            room = self._create_room([waiting[0], participant])
            waiting[1].set_result(room)
            return room

        future: asyncio.Future[Room] = asyncio.get_running_loop().create_future()
        self._waiting = (participant, future)
        try:
            return await asyncio.wait_for(asyncio.shield(future), timeout=self._bot_fill_seconds)
        except TimeoutError:
            if future.done():  # タイムアウトの直前にマッチが成立していた
                return future.result()
            self._clear_waiting(future)
            return self._create_room([participant, _new_bot()])
        except asyncio.CancelledError:
            self._clear_waiting(future)  # 待っている間に切断された
            raise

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

    def _clear_waiting(self, future: asyncio.Future[Room]) -> None:
        if self._waiting is not None and self._waiting[1] is future:
            self._waiting = None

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
