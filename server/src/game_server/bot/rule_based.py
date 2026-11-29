"""ルールベースBot. 盤面を見て進む方向を決める純粋関数."""

from game_server.domain import Direction, GameState, PlayerId, PlayerState, Position

# マスの価値. 相手のマスを奪うと点差が2縮まるため、空きマスより高くする
_VALUE_OPPONENT = 2
_VALUE_EMPTY = 1
_VALUE_OWN = 0


def choose_direction(state: GameState, player_id: PlayerId, *, lookahead: int = 5) -> Direction:
    """進む方向を決める.

    1. 各方向の直線上 lookahead マス先までの価値を評価し、最も高い方向を選ぶ
    2. どの方向にも価値がない（周りが自分の色だけ）なら、最も近い未獲得マスへ向かう
    同点なら現在の向きを優先し、向きが細かく揺れないようにする.
    """
    me = _find_player(state, player_id)
    occupied = {p.position for p in state.players if p.player_id != player_id}
    free = [d for d in _candidates(me.direction) if _is_free(state, occupied, me.position.moved(d))]
    if not free:
        return me.direction

    scores = {d: _ray_score(state, me, d, lookahead) for d in free}
    best = max(free, key=lambda d: scores[d])  # 同点なら先頭（現在の向き）が選ばれる
    if scores[best] > 0:
        return best

    target = _nearest_unowned(state, player_id, me.position)
    if target is None:
        return best
    here = _distance(me.position, target)
    for d in free:
        if _distance(me.position.moved(d), target) < here:
            return d
    return best


def _find_player(state: GameState, player_id: PlayerId) -> PlayerState:
    for p in state.players:
        if p.player_id == player_id:
            return p
    raise ValueError(f"プレイヤー {player_id} は試合に参加していません")


def _candidates(current: Direction) -> list[Direction]:
    return [current, *(d for d in Direction if d is not current)]


def _is_free(state: GameState, occupied: set[Position], pos: Position) -> bool:
    return state.config.contains(pos) and pos not in occupied


def _ray_score(state: GameState, me: PlayerState, direction: Direction, lookahead: int) -> int:
    score = 0
    pos = me.position
    for distance in range(1, lookahead + 1):
        pos = pos.moved(direction)
        if not state.config.contains(pos):
            break
        weight = lookahead - distance + 1  # 近いマスほど重視する
        score += weight * _cell_value(state.owner_at(pos), me.player_id)
    return score


def _cell_value(owner: PlayerId | None, player_id: PlayerId) -> int:
    if owner is None:
        return _VALUE_EMPTY
    return _VALUE_OWN if owner == player_id else _VALUE_OPPONENT


def _nearest_unowned(state: GameState, player_id: PlayerId, origin: Position) -> Position | None:
    width = state.config.width
    targets = (
        Position(i % width, i // width) for i, owner in enumerate(state.cells) if owner != player_id
    )
    return min(targets, key=lambda pos: _distance(origin, pos), default=None)


def _distance(a: Position, b: Position) -> int:
    return abs(a.x - b.x) + abs(a.y - b.y)
