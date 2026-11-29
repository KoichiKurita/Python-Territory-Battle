"""ゲームを進める純粋関数群. 同じ入力からは必ず同じ結果になる（決定論的）."""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import replace

from game_server.domain.model import (
    Direction,
    GameConfig,
    GameResult,
    GameState,
    PlayerId,
    PlayerState,
    Position,
)


def new_game(player_ids: Sequence[PlayerId], config: GameConfig | None = None) -> GameState:
    """プレイヤーを四隅に配置した初期状態を作る."""
    config = config or GameConfig()
    if not config.min_players <= len(player_ids) <= config.max_players:
        raise ValueError(f"人数は{config.min_players}〜{config.max_players}人にしてください")
    if len(set(player_ids)) != len(player_ids):
        raise ValueError("プレイヤーIDが重複しています")

    spawns = _spawn_points(config)[: len(player_ids)]
    players = tuple(
        PlayerState(player_id=pid, position=pos, direction=direction)
        for pid, (pos, direction) in zip(player_ids, spawns, strict=True)
    )
    empty: tuple[PlayerId | None, ...] = (None,) * (config.width * config.height)
    return GameState(
        config=config,
        tick=0,
        players=players,
        cells=_paint(config, empty, players),
    )


def step(state: GameState, inputs: Mapping[PlayerId, Direction] | None = None) -> GameState:
    """1ティック進める. 試合終了後は状態を変えない. 未知のプレイヤーの入力は無視する."""
    if state.is_finished:
        return state

    inputs = inputs or {}
    players = tuple(
        replace(p, direction=inputs.get(p.player_id, p.direction)) for p in state.players
    )

    next_tick = state.tick + 1
    if next_tick % state.config.move_interval_ticks == 0:
        players = _move_players(state.config, players)

    return GameState(
        config=state.config,
        tick=next_tick,
        players=players,
        cells=_paint(state.config, state.cells, players),
    )


def judge(state: GameState) -> GameResult:
    """塗ったマス数で勝敗を判定する. 1位が同数なら引き分け."""
    scores = state.scores()
    best = max(scores.values())
    leaders = [pid for pid, score in scores.items() if score == best]
    return GameResult(scores=scores, winner=leaders[0] if len(leaders) == 1 else None)


def _spawn_points(config: GameConfig) -> tuple[tuple[Position, Direction], ...]:
    right, bottom = config.width - 1, config.height - 1
    return (
        (Position(0, 0), Direction.RIGHT),
        (Position(right, bottom), Direction.LEFT),
        (Position(right, 0), Direction.DOWN),
        (Position(0, bottom), Direction.UP),
    )


def _move_players(config: GameConfig, players: tuple[PlayerState, ...]) -> tuple[PlayerState, ...]:
    """全員の移動を同時に解決する. 移動できないプレイヤーはその場に留まる."""
    occupied = {p.position for p in players}
    targets = [p.position.moved(p.direction) for p in players]
    target_counts = Counter(targets)

    moved: list[PlayerState] = []
    for player, target in zip(players, targets, strict=True):
        blocked = (
            not config.contains(target)  # 壁
            or target_counts[target] > 1  # 同じマスへ同時に進入
            or target in occupied  # 移動先に他プレイヤーがいる
        )
        moved.append(player if blocked else replace(player, position=target))
    return tuple(moved)


def _paint(
    config: GameConfig,
    cells: tuple[PlayerId | None, ...],
    players: tuple[PlayerState, ...],
) -> tuple[PlayerId | None, ...]:
    painted = list(cells)
    for p in players:
        painted[config.index_of(p.position)] = p.player_id
    return tuple(painted)
