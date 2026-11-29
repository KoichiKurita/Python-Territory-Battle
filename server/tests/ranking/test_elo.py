import pytest
from hypothesis import given
from hypothesis import strategies as st

from game_server.ranking.elo import (
    INITIAL_RATING,
    K_VS_HUMAN,
    Contestant,
    expected_score,
    update_ratings,
)


def test_equal_ratings_expect_half() -> None:
    assert expected_score(1500, 1500) == pytest.approx(0.5)


def test_winner_gains_and_loser_loses_same_amount() -> None:
    new = update_ratings([Contestant(1, 200, 1600), Contestant(2, 100, 1400)])
    assert new[1] > 1600
    assert new[2] < 1400
    assert abs((new[1] + new[2]) - 3000) <= 1  # 人間同士はほぼゼロサム（丸め誤差のみ）


def test_upset_moves_ratings_more_than_expected_win() -> None:
    expected_win = update_ratings([Contestant(1, 200, 1800), Contestant(2, 100, 1400)])
    upset = update_ratings([Contestant(1, 100, 1800), Contestant(2, 200, 1400)])
    assert upset[2] - 1400 > expected_win[1] - 1800  # 番狂わせほど大きく動く


def test_bot_is_not_rated_and_counts_less() -> None:
    vs_bot = update_ratings([Contestant(1, 200, INITIAL_RATING), Contestant(2, 100, None)])
    vs_human = update_ratings([Contestant(1, 200, INITIAL_RATING), Contestant(2, 100, 1200)])
    assert set(vs_bot) == {1}
    assert 0 < vs_bot[1] - INITIAL_RATING < vs_human[1] - INITIAL_RATING


def test_draw_between_equals_changes_nothing() -> None:
    assert update_ratings([Contestant(1, 50, 1500), Contestant(2, 50, 1500)]) == {
        1: 1500,
        2: 1500,
    }


def test_rejects_single_contestant() -> None:
    with pytest.raises(ValueError, match="2人以上"):
        update_ratings([Contestant(1, 10, 1500)])


@given(
    ratings=st.lists(st.one_of(st.none(), st.integers(800, 2400)), min_size=2, max_size=4),
    data=st.data(),
)
def test_top_scorer_never_loses_and_bottom_scorer_never_gains(
    ratings: list[int | None], data: st.DataObject
) -> None:
    scores = data.draw(
        st.lists(st.integers(0, 400), min_size=len(ratings), max_size=len(ratings), unique=True)
    )
    contestants = [
        Contestant(slot, score, rating)
        for slot, (rating, score) in enumerate(zip(ratings, scores, strict=True), start=1)
    ]
    new = update_ratings(contestants)

    top = max(contestants, key=lambda c: c.score)
    bottom = min(contestants, key=lambda c: c.score)
    if top.rating is not None:
        assert new[top.slot] >= top.rating
    if bottom.rating is not None:
        assert new[bottom.slot] <= bottom.rating
    for c in contestants:
        if c.rating is None:
            assert c.slot not in new  # Botにはレーティングを付けない
        else:
            assert abs(new[c.slot] - c.rating) <= K_VS_HUMAN
