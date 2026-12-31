import pytest
from hypothesis import given
from hypothesis import strategies as st

from game_server.domain import PlayerId
from game_server.session.matchmaking import MatchmakingPolicy, Ticket, find_pair

POLICY = MatchmakingPolicy(initial_gap=100, widen_per_second=100)


def ticket(name: str, rating: int, enqueued_at: float = 0.0) -> Ticket:
    return Ticket(PlayerId(name), rating, enqueued_at)


def names(pair: tuple[Ticket, Ticket] | None) -> set[str] | None:
    return None if pair is None else {t.player_id for t in pair}


def test_close_ratings_are_paired_immediately() -> None:
    assert names(find_pair([ticket("a", 1500), ticket("b", 1600)], 0.0, POLICY)) == {"a", "b"}


def test_far_ratings_are_paired_only_after_waiting() -> None:
    tickets = [ticket("a", 1500), ticket("b", 1800, enqueued_at=1.0)]
    assert find_pair(tickets, 1.9, POLICY) is None
    assert names(find_pair(tickets, 2.0, POLICY)) == {"a", "b"}


def test_closest_opponent_is_chosen() -> None:
    tickets = [ticket("a", 1500), ticket("b", 1590, 1.0), ticket("c", 1510, 2.0)]
    assert names(find_pair(tickets, 2.0, POLICY)) == {"a", "c"}


def test_others_can_be_paired_while_the_oldest_waits() -> None:
    tickets = [ticket("top", 2400), ticket("a", 1500, 0.1), ticket("b", 1500, 0.2)]
    assert names(find_pair(tickets, 0.2, POLICY)) == {"a", "b"}


@pytest.mark.parametrize("tickets", [[], [ticket("a", 1500)]])
def test_nobody_to_pair(tickets: list[Ticket]) -> None:
    assert find_pair(tickets, 100.0, POLICY) is None


@given(
    players=st.lists(st.tuples(st.integers(800, 2400), st.floats(0, 10)), max_size=8),
)
def test_pair_is_always_within_the_allowed_gap(players: list[tuple[int, float]]) -> None:
    now = 10.0
    tickets = [ticket(str(i), rating, at) for i, (rating, at) in enumerate(players)]
    pair = find_pair(tickets, now, POLICY)

    def allowed(a: Ticket, b: Ticket) -> bool:
        waited = now - min(a.enqueued_at, b.enqueued_at)
        return abs(a.rating - b.rating) <= POLICY.allowed_gap(waited)

    if pair is not None:
        a, b = pair
        assert a.player_id != b.player_id
        assert allowed(a, b)
    else:  # 組ませられる2人がいるのに見逃していないこと
        assert not any(allowed(a, b) for a in tickets for b in tickets if a is not b)
