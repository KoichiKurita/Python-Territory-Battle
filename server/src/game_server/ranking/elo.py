"""Eloレーティングの計算（純粋関数）. 2〜4人の対戦は総当たりの1対1として扱う."""

from collections.abc import Sequence
from dataclasses import dataclass

INITIAL_RATING = 1500
BOT_RATING = 1200  # Botは固定のレーティングを持つ相手として扱う
K_VS_HUMAN = 32
K_VS_BOT = 16  # Botを倒し続けるだけでは上位に行きにくくする


@dataclass(frozen=True, slots=True)
class Contestant:
    slot: int
    score: int
    rating: int | None  # Bot は None


def expected_score(rating: float, opponent: float) -> float:
    """rating のプレイヤーが opponent に勝つ期待値（0〜1）."""
    return 1 / (1 + 10 ** ((opponent - rating) / 400))


def update_ratings(contestants: Sequence[Contestant]) -> dict[int, int]:
    """人間の参加者の新しいレーティングを、スロット番号をキーにして返す."""
    if len(contestants) < 2:
        raise ValueError("レーティングの計算には2人以上必要です")

    opponents = len(contestants) - 1
    new_ratings: dict[int, int] = {}
    for me in contestants:
        my_rating = me.rating
        if my_rating is None:
            continue
        delta = 0.0
        for other in contestants:
            if other is me:
                continue
            k = K_VS_BOT if other.rating is None else K_VS_HUMAN
            opponent = BOT_RATING if other.rating is None else other.rating
            if me.score > other.score:
                actual = 1.0
            elif me.score == other.score:
                actual = 0.5
            else:
                actual = 0.0
            delta += k * (actual - expected_score(my_rating, opponent))
        new_ratings[me.slot] = round(my_rating + delta / opponents)
    return new_ratings
