import uuid
from typing import Any, cast

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from game_server.domain import GameConfig, PlayerId, judge
from game_server.matches.recorder import MatchRecorder
from game_server.matches.records import build_record
from game_server.session.protocol import ServerMessage
from game_server.session.room import Participant, Room

HUMAN_ID = uuid.uuid4()
FAST = GameConfig(width=5, height=5, tick_rate=50, move_interval_ticks=1, duration_seconds=1)


class StubConnection:
    def send(self, message: ServerMessage) -> None:
        pass

    def close(self, code: int, reason: str) -> None:
        pass


def finished_room() -> Room:
    participants = [
        Participant(PlayerId(str(HUMAN_ID)), "Ko1", StubConnection()),
        Participant(PlayerId("bot-1"), "Bot"),
    ]
    room = Room(uuid.uuid4().hex, participants, FAST)
    while not room.is_finished:
        room.advance()
    return room


def test_build_record_maps_participants_to_slots() -> None:
    room = finished_room()
    result = judge(room.state)
    record = build_record(room, result)

    assert record.match_id.hex == room.room_id
    human, bot = record.players
    assert (human.slot, human.user_id, human.is_bot) == (1, HUMAN_ID, False)
    assert (bot.slot, bot.user_id, bot.is_bot) == (2, None, True)
    assert human.score == result.scores[PlayerId(str(HUMAN_ID))]

    expected = {None: None, str(HUMAN_ID): 1, "bot-1": 2}[result.winner]
    assert record.winner_slot == expected


@pytest.mark.anyio
async def test_recorder_logs_and_does_not_raise_when_db_is_down(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class BrokenSessionmaker:
        def begin(self) -> Any:
            raise OSError("db down")

    recorder = MatchRecorder(cast("async_sessionmaker[AsyncSession]", BrokenSessionmaker()))
    room = finished_room()
    await recorder(room, judge(room.state))  # 例外が外に出ないこと
    assert "保存に失敗" in caplog.text
