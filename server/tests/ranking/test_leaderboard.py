import uuid

import pytest
from fakeredis import FakeAsyncRedis, FakeServer

from game_server.ranking.leaderboard import Leaderboard
from game_server.ranking.types import RatingUpdate

pytestmark = pytest.mark.anyio


@pytest.fixture
def leaderboard() -> Leaderboard:
    return Leaderboard(FakeAsyncRedis(server=FakeServer(), decode_responses=True))


def rated(nickname: str, rating: int) -> RatingUpdate:
    return RatingUpdate(uuid.uuid4(), nickname, rating)


async def test_top_is_ordered_by_rating(leaderboard: Leaderboard) -> None:
    a, b, c = rated("A", 1500), rated("B", 1700), rated("C", 1600)
    await leaderboard.update([a, b, c])
    top = await leaderboard.top(2)
    assert [(e.rank, e.nickname, e.rating) for e in top] == [(1, "B", 1700), (2, "C", 1600)]
    assert top[0].user_id == b.user_id


async def test_update_overwrites_rating_and_nickname(leaderboard: Leaderboard) -> None:
    a = rated("old", 1500)
    await leaderboard.update([a])
    await leaderboard.update([RatingUpdate(a.user_id, "new", 1550)])
    [entry] = await leaderboard.top(10)
    assert (entry.nickname, entry.rating) == ("new", 1550)


async def test_entry_of_returns_rank_or_none(leaderboard: Leaderboard) -> None:
    a, b = rated("A", 1500), rated("B", 1600)
    await leaderboard.update([a, b])
    entry = await leaderboard.entry_of(a.user_id)
    assert entry is not None
    assert entry.rank == 2
    assert await leaderboard.entry_of(uuid.uuid4()) is None


async def test_rebuild_replaces_all_entries(leaderboard: Leaderboard) -> None:
    await leaderboard.update([rated("stale", 9999)])
    fresh = rated("fresh", 1500)
    await leaderboard.rebuild([fresh])
    assert [e.nickname for e in await leaderboard.top(10)] == ["fresh"]

    await leaderboard.rebuild([])
    assert await leaderboard.top(10) == []
