import pytest
from pydantic import ValidationError

from game_server.session.protocol import (
    AuthMessage,
    ClientMessage,
    InputMessage,
    JoinMessage,
    client_message_adapter,
)


def parse(raw: str) -> ClientMessage:
    return client_message_adapter.validate_json(raw)


def test_parses_each_client_message_type() -> None:
    assert isinstance(parse('{"type": "auth", "token": "t"}'), AuthMessage)
    join = parse('{"type": "join"}')
    assert isinstance(join, JoinMessage)
    assert join.mode == "quick"
    move = parse('{"type": "input", "seq": 1, "direction": "up"}')
    assert isinstance(move, InputMessage)


@pytest.mark.parametrize(
    "raw",
    [
        '{"type": "hack"}',  # 未定義の種類
        '{"type": "input", "seq": -1, "direction": "up"}',  # 負のseq
        '{"type": "input", "seq": 1, "direction": "jump"}',  # 未定義の方向
        '{"type": "input", "seq": 1, "direction": "up", "speed": 99}',  # 未定義のフィールド
        '{"type": "auth", "token": ""}',  # 空のトークン
        "not json",
    ],
)
def test_rejects_invalid_messages(raw: str) -> None:
    with pytest.raises(ValidationError):
        parse(raw)
