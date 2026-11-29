import uuid

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from game_server.db.models import User
from game_server.domain import GameConfig, PlayerId, judge
from game_server.matches.recorder import MatchRecorder
from game_server.matches.records import MatchRecord, PlayerRecord
from game_server.matches.repository import MatchRepository
from game_server.session.room import Participant, Room

pytestmark = pytest.mark.anyio

Sessionmaker = async_sessionmaker[AsyncSession]


def make_record(
    *, user_id: uuid.UUID | None = None, nickname: str = "Ko1", bot_user_id: uuid.UUID | None = None
) -> MatchRecord:
    return MatchRecord(
        match_id=uuid.uuid4(),
        width=20,
        height=20,
        duration_ticks=1800,
        winner_slot=1,
        players=(
            PlayerRecord(
                slot=1,
                user_id=user_id or uuid.uuid4(),
                nickname=nickname,
                is_bot=False,
                score=120,
            ),
            PlayerRecord(slot=2, user_id=bot_user_id, nickname="Bot", is_bot=True, score=80),
        ),
    )


async def save(sessionmaker: Sessionmaker, record: MatchRecord) -> None:
    async with sessionmaker.begin() as session:
        await MatchRepository(session).save(record)


async def test_saves_match_with_players(db_sessionmaker: Sessionmaker) -> None:
    record = make_record()
    await save(db_sessionmaker, record)

    async with db_sessionmaker() as session:
        saved = await MatchRepository(session).get(record.match_id)
    assert saved is not None
    assert saved.winner_slot == 1
    assert [(p.slot, p.is_bot, p.score) for p in saved.players] == [(1, False, 120), (2, True, 80)]


async def test_nickname_is_updated_but_history_keeps_old_name(
    db_sessionmaker: Sessionmaker,
) -> None:
    user_id = uuid.uuid4()
    first = make_record(user_id=user_id, nickname="old")
    await save(db_sessionmaker, first)
    await save(db_sessionmaker, make_record(user_id=user_id, nickname="new"))

    async with db_sessionmaker() as session:
        user = await session.get(User, user_id)
        old_match = await MatchRepository(session).get(first.match_id)
    assert user is not None
    assert user.nickname == "new"
    assert old_match is not None
    assert old_match.players[0].nickname == "old"  # 過去の試合には当時の名前が残る


async def test_check_constraint_rejects_bot_with_user(db_sessionmaker: Sessionmaker) -> None:
    with pytest.raises(IntegrityError):
        await save(db_sessionmaker, make_record(bot_user_id=uuid.uuid4()))


async def test_recorder_saves_finished_room(db_sessionmaker: Sessionmaker) -> None:
    class StubConnection:
        def send(self, message: object) -> None:
            pass

        def close(self, code: int, reason: str) -> None:
            pass

    human_id = uuid.uuid4()
    config = GameConfig(width=5, height=5, tick_rate=50, move_interval_ticks=1, duration_seconds=1)
    room = Room(
        uuid.uuid4().hex,
        [
            Participant(PlayerId(str(human_id)), "Ko1", StubConnection()),
            Participant(PlayerId("bot-1"), "Bot"),
        ],
        config,
    )
    while not room.is_finished:
        room.advance()

    await MatchRecorder(db_sessionmaker)(room, judge(room.state))

    async with db_sessionmaker() as session:
        saved = await MatchRepository(session).get(uuid.UUID(room.room_id))
    assert saved is not None
    assert saved.players[0].user_id == human_id
