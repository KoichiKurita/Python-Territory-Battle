"""入力ログとDBに保存するJSONの相互変換."""

from dataclasses import asdict

from game_server.domain import GameConfig
from game_server.replays.log import InputEvent, InputLog
from game_server.session.protocol import DirectionName, from_direction, to_direction

type EncodedEvent = tuple[int, int, DirectionName]  # [ティック, プレイヤー番号, 向き]


def encode_config(config: GameConfig) -> dict[str, int]:
    return asdict(config)


def encode_events(events: tuple[InputEvent, ...]) -> list[EncodedEvent]:
    return [(e.tick, e.slot, from_direction(e.direction)) for e in events]


def decode(config: dict[str, int], events: list[EncodedEvent], player_count: int) -> InputLog:
    return InputLog(
        config=GameConfig(**config),
        player_count=player_count,
        events=tuple(InputEvent(tick, slot, to_direction(name)) for tick, slot, name in events),
    )
