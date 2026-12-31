"""マッチングのルール（純粋なロジック）. 誰と誰を組ませるかだけを決める."""

from collections.abc import Sequence
from dataclasses import dataclass

from game_server.domain import PlayerId


@dataclass(frozen=True, slots=True)
class Ticket:
    """対戦相手を待っているプレイヤー."""

    player_id: PlayerId
    rating: int
    enqueued_at: float  # 秒


@dataclass(frozen=True, slots=True)
class MatchmakingPolicy:
    """許容するレート差. 待ち時間が長くなるほど広げる."""

    initial_gap: int = 100
    widen_per_second: int = 100

    def allowed_gap(self, waited: float) -> float:
        return self.initial_gap + self.widen_per_second * max(0.0, waited)


def find_pair(
    tickets: Sequence[Ticket], now: float, policy: MatchmakingPolicy
) -> tuple[Ticket, Ticket] | None:
    """組ませる2人を選ぶ. いなければ None.

    長く待っている人から順に、許容範囲の中で最もレートが近い相手を探す.
    許容範囲は、2人のうち長く待っている方の待ち時間で決まる.
    """
    queue = sorted(tickets, key=lambda t: t.enqueued_at)
    for i, ticket in enumerate(queue):
        others = queue[i + 1 :]
        if not others:
            break
        closest = min(others, key=lambda t: abs(t.rating - ticket.rating))
        gap = abs(closest.rating - ticket.rating)
        if gap <= policy.allowed_gap(now - ticket.enqueued_at):
            return ticket, closest
    return None
