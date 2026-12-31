import asyncio
import uuid
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from game_server.db.models import User
from game_server.domain import PlayerId
from game_server.ranking.elo import INITIAL_RATING
from game_server.ranking.ratings import RatingReader
from game_server.session.lobby import Lobby, SupersededError
from game_server.session.matchmaking import MatchmakingPolicy
from game_server.session.protocol import ServerMessage
from game_server.session.room import Participant

pytestmark = pytest.mark.anyio

RATINGS = {"low": 1400, "mid": 1500, "high": 1900}


class StubConnection:
    def send(self, message: ServerMessage) -> None:
        pass

    def close(self, code: int, reason: str) -> None:
        pass


async def rating_of(player_id: PlayerId) -> int:
    return RATINGS[player_id]


def human(name: str) -> Participant:
    return Participant(PlayerId(name), name, StubConnection())


@pytest.fixture
async def lobby() -> AsyncIterator[Lobby]:
    policy = MatchmakingPolicy(initial_gap=100, widen_per_second=1000)
    lobby = Lobby(bot_fill_seconds=1.0, policy=policy, rating_of=rating_of)
    yield lobby
    await lobby.shutdown()


async def test_players_with_close_ratings_share_a_room(lobby: Lobby) -> None:
    rooms = await asyncio.gather(
        lobby.find_match(human("low"), "quick"), lobby.find_match(human("mid"), "quick")
    )
    assert rooms[0] is rooms[1]


async def test_allowed_gap_widens_while_waiting(lobby: Lobby) -> None:
    loop = asyncio.get_running_loop()
    started = loop.time()
    rooms = await asyncio.gather(
        lobby.find_match(human("mid"), "quick"), lobby.find_match(human("high"), "quick")
    )
    assert rooms[0] is rooms[1]
    assert loop.time() - started >= 0.3  # レート差400を許容するまで待つ


async def test_falls_back_to_bot_when_no_one_is_close_enough() -> None:
    policy = MatchmakingPolicy(initial_gap=10, widen_per_second=0)
    lobby = Lobby(bot_fill_seconds=0.1, policy=policy, rating_of=rating_of)
    rooms = await asyncio.gather(
        lobby.find_match(human("low"), "quick"), lobby.find_match(human("high"), "quick")
    )
    assert rooms[0] is not rooms[1]
    assert all(room.participants[1].is_bot for room in rooms)
    await lobby.shutdown()


@pytest.mark.parametrize("mode", ["quick", "bot"])
async def test_newer_connection_of_same_player_wins(lobby: Lobby, mode: str) -> None:
    first = asyncio.create_task(lobby.find_match(human("mid"), "quick"))
    await asyncio.sleep(0.05)
    room = await lobby.find_match(human("mid"), "bot" if mode == "bot" else "quick")
    with pytest.raises(SupersededError):
        await first
    assert room.participants[0].player_id == "mid"
    assert lobby.active_rooms == 1  # 1人が2つの試合に同時に参加しない


async def test_rating_reader(db_sessionmaker: async_sessionmaker[AsyncSession]) -> None:
    user_id = uuid.uuid4()
    async with db_sessionmaker.begin() as session:
        session.add(User(id=user_id, nickname="Ko1"))
        await session.flush()
        await session.execute(update(User).values(rating=1720))
    reader = RatingReader(db_sessionmaker)
    assert await reader(PlayerId(str(user_id))) == 1720
    assert await reader(PlayerId(str(uuid.uuid4()))) == INITIAL_RATING


async def test_rating_reader_falls_back_when_db_is_down() -> None:
    engine = create_async_engine("postgresql+asyncpg://u:p@127.0.0.1:1/db")
    reader = RatingReader(async_sessionmaker(engine))
    assert await reader(PlayerId(str(uuid.uuid4()))) == INITIAL_RATING
