"""入力ログから試合を再現する（DB・通信に依存しない純粋なロジック）."""

from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from game_server.domain import Direction, GameConfig, GameState, PlayerId, new_game, step

# ゲームルール（domain）の挙動を変えたら増やす. 古いルールで記録したログは再生できなくなる
RULES_VERSION = 1


@dataclass(frozen=True, slots=True)
class InputEvent:
    """tick に進むとき、slot のプレイヤーの向きが direction に変わった."""

    tick: int
    slot: int  # プレイヤー番号（1始まり）
    direction: Direction


@dataclass(frozen=True, slots=True)
class InputLog:
    config: GameConfig
    player_count: int
    events: tuple[InputEvent, ...]


def replay_states(log: InputLog) -> Iterator[GameState]:
    """初期状態から終了まで、1ティックごとの状態を順に返す."""
    ids = [PlayerId(str(slot)) for slot in range(1, log.player_count + 1)]
    inputs = _group_by_tick(log.events, ids)
    state = new_game(ids, log.config)
    yield state
    while not state.is_finished:
        state = step(state, inputs.get(state.tick + 1))
        yield state


def _group_by_tick(
    events: Sequence[InputEvent], ids: Sequence[PlayerId]
) -> dict[int, dict[PlayerId, Direction]]:
    grouped: defaultdict[int, dict[PlayerId, Direction]] = defaultdict(dict)
    for e in events:
        grouped[e.tick][ids[e.slot - 1]] = e.direction
    return dict(grouped)
