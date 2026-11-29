import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from game_server.bot import choose_direction
from game_server.bot.simulate import render, run_match
from game_server.domain import (
    Direction,
    GameConfig,
    GameState,
    PlayerId,
    PlayerState,
    Position,
    judge,
    new_game,
    step,
)

BOT = PlayerId("bot")
FOE = PlayerId("foe")
SMALL = GameConfig(width=5, height=5, tick_rate=10, move_interval_ticks=1, duration_seconds=3)


def place(
    config: GameConfig, *players: PlayerState, owned: dict[Position, PlayerId] | None = None
) -> GameState:
    """任意の配置・塗り状態を作るテスト用ヘルパー."""
    cells: list[PlayerId | None] = [None] * (config.width * config.height)
    for pos, owner in (owned or {}).items():
        cells[config.index_of(pos)] = owner
    for p in players:
        cells[config.index_of(p.position)] = p.player_id
    return GameState(config=config, tick=0, players=players, cells=tuple(cells))


def test_avoids_wall() -> None:
    state = place(
        SMALL,
        PlayerState(BOT, Position(4, 2), Direction.RIGHT),
        PlayerState(FOE, Position(0, 0), Direction.UP),
    )
    assert choose_direction(state, BOT) is not Direction.RIGHT


def test_does_not_walk_into_other_player() -> None:
    state = place(
        SMALL,
        PlayerState(BOT, Position(2, 2), Direction.RIGHT),
        PlayerState(FOE, Position(3, 2), Direction.LEFT),
    )
    assert choose_direction(state, BOT) is not Direction.RIGHT


def test_prefers_empty_cells_over_own_cells() -> None:
    own = [Position(2, 1), Position(2, 0), Position(1, 2), Position(0, 2), Position(2, 3)]
    state = place(
        SMALL,
        PlayerState(BOT, Position(2, 2), Direction.UP),
        PlayerState(FOE, Position(0, 4), Direction.UP),
        owned=dict.fromkeys([*own, Position(2, 4)], BOT),
    )
    assert choose_direction(state, BOT) is Direction.RIGHT


def test_prefers_opponent_cells_over_empty_cells() -> None:
    state = place(
        SMALL,
        PlayerState(BOT, Position(2, 2), Direction.UP),
        PlayerState(FOE, Position(0, 4), Direction.UP),
        owned=dict.fromkeys([Position(3, 2), Position(4, 2)], FOE),
    )
    assert choose_direction(state, BOT) is Direction.RIGHT


def test_keeps_current_direction_on_tie() -> None:
    state = place(
        SMALL,
        PlayerState(BOT, Position(2, 2), Direction.DOWN),
        PlayerState(FOE, Position(0, 0), Direction.RIGHT),
    )
    assert choose_direction(state, BOT) is Direction.DOWN


def test_heads_to_nearest_unowned_cell_when_surrounded_by_own_color() -> None:
    all_cells = [Position(x, y) for y in range(5) for x in range(5)]
    owned = {pos: BOT for pos in all_cells if pos != Position(4, 4)}
    state = place(
        SMALL,
        PlayerState(BOT, Position(3, 3), Direction.UP),
        PlayerState(FOE, Position(0, 0), Direction.RIGHT),
        owned=owned,
    )
    assert choose_direction(state, BOT, lookahead=1) in {Direction.DOWN, Direction.RIGHT}


def test_rejects_unknown_player() -> None:
    with pytest.raises(ValueError, match="参加していません"):
        choose_direction(new_game([BOT, FOE], SMALL), PlayerId("ghost"))


def test_bot_beats_idle_player() -> None:
    state = new_game([BOT, FOE], SMALL)
    while not state.is_finished:
        # FOEは右下の角で下（壁）を向き続けるので動かない
        state = step(state, {BOT: choose_direction(state, BOT), FOE: Direction.DOWN})
    assert judge(state).winner == BOT


def test_bot_match_finishes_and_renders_board() -> None:
    state = run_match([PlayerId("b1"), PlayerId("b2")], SMALL)
    assert state.is_finished
    rows = render(state).splitlines()
    assert len(rows) == SMALL.height
    assert all(len(row) == SMALL.width for row in rows)


tick_inputs = st.dictionaries(st.sampled_from([BOT, FOE]), st.sampled_from(list(Direction)))


@settings(max_examples=100, deadline=None)
@given(st.lists(tick_inputs, max_size=40))
def test_never_chooses_blocked_move_when_free_one_exists(
    inputs: list[dict[PlayerId, Direction]],
) -> None:
    config = GameConfig(width=6, height=6, move_interval_ticks=1)
    state = new_game([BOT, FOE], config)
    for tick_input in inputs:
        state = step(state, tick_input)

    me, foe = state.players

    def is_free(direction: Direction) -> bool:
        nxt = me.position.moved(direction)
        return config.contains(nxt) and nxt != foe.position

    if any(is_free(d) for d in Direction):
        assert is_free(choose_direction(state, BOT))
