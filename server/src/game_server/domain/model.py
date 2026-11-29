"""ゲームのドメインモデル. すべて不変オブジェクトとして扱う."""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from typing import NewType

PlayerId = NewType("PlayerId", str)


class Direction(Enum):
    """移動方向. 値は (dx, dy)."""

    UP = (0, -1)
    DOWN = (0, 1)
    LEFT = (-1, 0)
    RIGHT = (1, 0)

    @property
    def dx(self) -> int:
        return self.value[0]

    @property
    def dy(self) -> int:
        return self.value[1]


@dataclass(frozen=True, slots=True)
class Position:
    x: int
    y: int

    def moved(self, direction: Direction) -> Position:
        return Position(self.x + direction.dx, self.y + direction.dy)


@dataclass(frozen=True, slots=True)
class GameConfig:
    """試合のルール設定."""

    width: int = 20
    height: int = 20
    tick_rate: int = 20  # 1秒あたりのティック数
    move_interval_ticks: int = 4  # 何ティックごとに1マス進むか
    duration_seconds: int = 90
    min_players: int = 2
    max_players: int = 4

    def __post_init__(self) -> None:
        if self.width < 2 or self.height < 2:
            raise ValueError("盤面は2×2以上にしてください")
        if self.tick_rate < 1 or self.move_interval_ticks < 1 or self.duration_seconds < 1:
            raise ValueError("ティック・移動間隔・試合時間は1以上にしてください")
        if not 2 <= self.min_players <= self.max_players <= 4:
            raise ValueError("人数は2〜4人の範囲で設定してください")

    @property
    def duration_ticks(self) -> int:
        return self.tick_rate * self.duration_seconds

    def contains(self, pos: Position) -> bool:
        return 0 <= pos.x < self.width and 0 <= pos.y < self.height

    def index_of(self, pos: Position) -> int:
        return pos.y * self.width + pos.x


@dataclass(frozen=True, slots=True)
class PlayerState:
    player_id: PlayerId
    position: Position
    direction: Direction


@dataclass(frozen=True, slots=True)
class GameState:
    """ある時点の試合状態. cells は盤面を1次元に並べた各マスの所有者."""

    config: GameConfig
    tick: int
    players: tuple[PlayerState, ...]
    cells: tuple[PlayerId | None, ...]

    @property
    def is_finished(self) -> bool:
        return self.tick >= self.config.duration_ticks

    def owner_at(self, pos: Position) -> PlayerId | None:
        return self.cells[self.config.index_of(pos)]

    def scores(self) -> dict[PlayerId, int]:
        counts = Counter(owner for owner in self.cells if owner is not None)
        return {p.player_id: counts[p.player_id] for p in self.players}


@dataclass(frozen=True, slots=True)
class GameResult:
    scores: Mapping[PlayerId, int]
    winner: PlayerId | None  # 引き分けは None
