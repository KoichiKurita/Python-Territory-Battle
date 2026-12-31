import pytest

from game_server.domain import GameConfig, GameResult, PlayerId
from game_server.session.protocol import (
    DirectionName,
    InputMessage,
    MatchEndedMessage,
    MatchStartedMessage,
    ServerMessage,
    StateMessage,
)
from game_server.session.room import Participant, Room

ALICE = PlayerId("alice")
BOT = PlayerId("bot-1")
# 5×5・毎ティック移動・50Hz×1秒（50ティックで終了）
FAST = GameConfig(width=5, height=5, tick_rate=50, move_interval_ticks=1, duration_seconds=1)


class FakeConnection:
    def __init__(self) -> None:
        self.sent: list[ServerMessage] = []
        self.closed: tuple[int, str] | None = None

    def send(self, message: ServerMessage) -> None:
        self.sent.append(message)

    def close(self, code: int, reason: str) -> None:
        self.closed = (code, reason)


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def make_room(clock: FakeClock | None = None) -> tuple[Room, FakeConnection]:
    conn = FakeConnection()
    participants = [Participant(ALICE, "Ko1", conn), Participant(BOT, "Bot")]
    return Room("room-1", participants, FAST, now=clock or FakeClock()), conn


def move(seq: int, direction: DirectionName = "down") -> InputMessage:
    return InputMessage(type="input", seq=seq, direction=direction)


def test_start_sends_snapshot_to_humans() -> None:
    room, conn = make_room()
    room.start()
    [message] = conn.sent
    assert isinstance(message, MatchStartedMessage)
    assert message.you == 1
    assert [p.is_bot for p in message.players] == [False, True]
    assert len(message.cells) == 25
    assert message.cells[0] == 1
    assert message.cells[24] == 2


def test_advance_broadcasts_only_changed_cells() -> None:
    room, conn = make_room()
    room.advance()
    message = conn.sent[-1]
    assert isinstance(message, StateMessage)
    assert message.tick == 1
    assert (1, 1) in message.changed  # Aliceが (1, 0) に進んで塗った
    assert all(owner != 0 for _, owner in message.changed)


def test_accepted_input_changes_direction_and_is_acked() -> None:
    room, conn = make_room()
    assert room.submit_input(ALICE, move(seq=0, direction="down"))
    room.advance()
    message = conn.sent[-1]
    assert isinstance(message, StateMessage)
    assert message.last_seq == 0
    me = next(p for p in message.players if p.index == 1)
    assert (me.x, me.y, me.direction) == (0, 1, "down")


def test_stale_or_replayed_input_is_rejected() -> None:
    room, _ = make_room()
    assert room.submit_input(ALICE, move(seq=5))
    assert not room.submit_input(ALICE, move(seq=5))
    assert not room.submit_input(ALICE, move(seq=3))


def test_rate_limit_drops_excess_inputs() -> None:
    clock = FakeClock()
    room, _ = make_room(clock)
    accepted = [room.submit_input(ALICE, move(seq=i)) for i in range(20)]
    assert accepted.count(True) == 15
    clock.now = 1.0  # 1秒経過すると、また受け付ける
    assert room.submit_input(ALICE, move(seq=100))


def test_input_from_unknown_or_bot_player_is_rejected() -> None:
    room, _ = make_room()
    assert not room.submit_input(PlayerId("mallory"), move(seq=0))
    assert not room.submit_input(BOT, move(seq=0))


def test_disconnected_player_is_taken_over_by_bot() -> None:
    room, conn = make_room()
    room.disconnect(ALICE)
    assert room.is_bot_controlled(ALICE)
    assert not room.submit_input(ALICE, move(seq=0))

    sent_before = len(conn.sent)
    room.advance()
    assert len(conn.sent) == sent_before  # 切断済みのクライアントには送らない


def test_match_end_is_broadcast_and_inputs_are_closed() -> None:
    room, conn = make_room()
    while not room.is_finished:
        room.advance()
    message = conn.sent[-1]
    assert isinstance(message, MatchEndedMessage)
    assert len(message.scores) == 2
    assert not room.submit_input(ALICE, move(seq=999))


@pytest.mark.anyio
async def test_run_plays_to_the_end_and_notifies() -> None:
    finished: list[GameResult] = []

    async def on_finish(room: Room, result: GameResult) -> None:
        finished.append(result)

    conn = FakeConnection()
    participants = [Participant(ALICE, "Ko1", conn), Participant(BOT, "Bot")]
    room = Room("room-2", participants, FAST, on_finish=on_finish)

    result = await room.run()

    assert finished == [result]
    assert conn.closed == (1000, "match finished")
    assert isinstance(conn.sent[0], MatchStartedMessage)
    assert isinstance(conn.sent[-1], MatchEndedMessage)


def test_reconnect_restores_control_and_sends_snapshot() -> None:
    room, old = make_room()
    room.submit_input(ALICE, move(seq=10))
    room.advance()
    room.disconnect(ALICE, old)
    assert room.is_bot_controlled(ALICE)

    new = FakeConnection()
    assert room.reconnect(ALICE, new)

    assert not room.is_bot_controlled(ALICE)
    [snapshot] = new.sent
    assert isinstance(snapshot, MatchStartedMessage)
    assert snapshot.tick == 1
    assert room.submit_input(ALICE, move(seq=0))  # seq は0から数え直す


def test_late_disconnect_of_old_connection_is_ignored() -> None:
    room, old = make_room()
    new = FakeConnection()
    assert room.reconnect(ALICE, new)
    assert old.closed == (4409, "replaced")

    room.disconnect(ALICE, old)
    assert not room.is_bot_controlled(ALICE)


def test_reconnect_is_rejected_for_bot_unknown_or_finished() -> None:
    room, _ = make_room()
    assert not room.reconnect(BOT, FakeConnection())
    assert not room.reconnect(PlayerId("mallory"), FakeConnection())
    while not room.is_finished:
        room.advance()
    assert not room.reconnect(ALICE, FakeConnection())
