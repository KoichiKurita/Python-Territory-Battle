from dataclasses import replace

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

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

A = PlayerId("alice")
B = PlayerId("bob")
# 毎ティック1マス動く小さな盤面（10ティックで終了）
FAST = GameConfig(width=5, height=5, tick_rate=10, move_interval_ticks=1, duration_seconds=1)


def place(config: GameConfig, *players: PlayerState) -> GameState:
    """任意の位置にプレイヤーを置いた状態を作るテスト用ヘルパー."""
    cells: list[PlayerId | None] = [None] * (config.width * config.height)
    for p in players:
        cells[config.index_of(p.position)] = p.player_id
    return GameState(config=config, tick=0, players=players, cells=tuple(cells))


class TestNewGame:
    def test_spawns_on_opposite_corners_and_paints_them(self) -> None:
        state = new_game([A, B])
        assert state.players[0].position == Position(0, 0)
        assert state.players[1].position == Position(19, 19)
        assert state.scores() == {A: 1, B: 1}

    @pytest.mark.parametrize("ids", [[A], [PlayerId(f"p{i}") for i in range(5)]])
    def test_rejects_invalid_player_count(self, ids: list[PlayerId]) -> None:
        with pytest.raises(ValueError, match="人数"):
            new_game(ids)

    def test_rejects_duplicate_ids(self) -> None:
        with pytest.raises(ValueError, match="重複"):
            new_game([A, A])


class TestMovement:
    def test_moves_only_on_move_interval(self) -> None:
        state = new_game([A, B], GameConfig(move_interval_ticks=4))
        for _ in range(3):
            state = step(state)
        assert state.players[0].position == Position(0, 0)
        state = step(state)
        assert state.players[0].position == Position(1, 0)

    def test_input_changes_direction_and_paints_path(self) -> None:
        state = place(
            FAST,
            PlayerState(A, Position(2, 2), Direction.RIGHT),
            PlayerState(B, Position(0, 0), Direction.UP),
        )
        state = step(state, {A: Direction.DOWN})
        assert state.players[0].position == Position(2, 3)
        assert state.owner_at(Position(2, 2)) == A
        assert state.owner_at(Position(2, 3)) == A

    def test_unknown_player_input_is_ignored(self) -> None:
        state = new_game([A, B], FAST)
        assert step(state, {PlayerId("mallory"): Direction.DOWN}) == step(state)

    def test_wall_blocks_movement(self) -> None:
        state = place(
            FAST,
            PlayerState(A, Position(4, 0), Direction.RIGHT),
            PlayerState(B, Position(0, 4), Direction.DOWN),
        )
        state = step(state)
        assert state.players[0].position == Position(4, 0)
        assert state.players[1].position == Position(0, 4)

    def test_both_stay_when_entering_same_cell(self) -> None:
        state = place(
            FAST,
            PlayerState(A, Position(1, 2), Direction.RIGHT),
            PlayerState(B, Position(3, 2), Direction.LEFT),
        )
        state = step(state)
        assert state.players[0].position == Position(1, 2)
        assert state.players[1].position == Position(3, 2)

    def test_cannot_swap_positions(self) -> None:
        state = place(
            FAST,
            PlayerState(A, Position(1, 2), Direction.RIGHT),
            PlayerState(B, Position(2, 2), Direction.LEFT),
        )
        state = step(state)
        assert state.players[0].position == Position(1, 2)
        assert state.players[1].position == Position(2, 2)

    def test_overwrites_opponent_cells(self) -> None:
        state = place(
            FAST,
            PlayerState(A, Position(1, 1), Direction.RIGHT),
            PlayerState(B, Position(4, 4), Direction.UP),
        )
        cells = list(state.cells)
        cells[FAST.index_of(Position(2, 1))] = B
        state = step(replace(state, cells=tuple(cells)))
        assert state.owner_at(Position(2, 1)) == A


class TestFinishAndJudge:
    def test_finishes_after_duration_and_ignores_further_steps(self) -> None:
        state = new_game([A, B], FAST)
        for _ in range(FAST.duration_ticks):
            state = step(state)
        assert state.is_finished
        assert step(state, {A: Direction.DOWN}) is state

    def test_player_with_most_cells_wins(self) -> None:
        state = new_game([A, B], FAST)
        state = step(state, {B: Direction.DOWN})  # Bは壁に向かって動けない
        result = judge(state)
        assert result.scores == {A: 2, B: 1}
        assert result.winner == A

    def test_tie_is_draw(self) -> None:
        assert judge(new_game([A, B], FAST)).winner is None


# --- プロパティベーステスト：どんな入力列でも成り立つ性質を検証する ---
tick_inputs = st.dictionaries(st.sampled_from([A, B]), st.sampled_from(list(Direction)))


@settings(max_examples=200, deadline=None)
@given(st.lists(tick_inputs, max_size=60))
def test_invariants_hold_for_any_inputs(inputs: list[dict[PlayerId, Direction]]) -> None:
    config = GameConfig(width=6, height=6, move_interval_ticks=1)
    state = new_game([A, B], config)
    for tick_input in inputs:
        before = state
        state = step(state, tick_input)

        positions = [p.position for p in state.players]
        assert state.tick == before.tick + 1
        assert len(set(positions)) == len(positions)  # 同じマスに2人いない
        assert all(config.contains(pos) for pos in positions)  # 盤面の外に出ない
        assert all(state.owner_at(p.position) == p.player_id for p in state.players)
        for prev, now in zip(before.players, state.players, strict=True):
            moved = abs(now.position.x - prev.position.x) + abs(now.position.y - prev.position.y)
            assert moved <= 1  # 1ティックで進めるのは最大1マス


@settings(max_examples=50, deadline=None)
@given(st.lists(tick_inputs, max_size=60))
def test_same_inputs_produce_same_state(inputs: list[dict[PlayerId, Direction]]) -> None:
    def run() -> GameState:
        state = new_game([A, B])
        for tick_input in inputs:
            state = step(state, tick_input)
        return state

    assert run() == run()  # 決定論的 → 入力ログだけでリプレイできる
