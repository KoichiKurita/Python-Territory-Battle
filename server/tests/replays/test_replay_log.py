import hashlib

from hypothesis import given, settings
from hypothesis import strategies as st

from game_server.domain import Direction, GameConfig, PlayerId, judge
from game_server.replays.codec import decode, encode_config, encode_events
from game_server.replays.log import InputEvent, InputLog, replay_states
from game_server.replays.schemas import build_frames
from game_server.session.protocol import DirectionName, InputMessage, ServerMessage
from game_server.session.room import Participant, Room

SMALL = GameConfig(width=6, height=6, tick_rate=20, move_interval_ticks=2, duration_seconds=3)
ALICE = PlayerId("alice")


class StubConnection:
    def send(self, message: ServerMessage) -> None:
        pass

    def close(self, code: int, reason: str) -> None:
        pass


def play(
    moves: dict[int, DirectionName], disconnect_at: int | None = None, reconnect_at: int = 0
) -> Room:
    """指定したティックで入力・切断・復帰しながら、Botと最後まで対戦する."""
    room = Room(
        "room",
        [Participant(ALICE, "Ko1", StubConnection()), Participant(PlayerId("b"), "B")],
        SMALL,
    )
    while not room.is_finished:
        tick = room.state.tick
        if tick == disconnect_at:
            room.disconnect(ALICE)
        elif disconnect_at is not None and tick == disconnect_at + reconnect_at:
            room.reconnect(ALICE, StubConnection())
        if tick in moves:
            room.submit_input(ALICE, InputMessage(type="input", seq=tick, direction=moves[tick]))
        room.advance()
    return room


directions: st.SearchStrategy[DirectionName] = st.sampled_from(["up", "down", "left", "right"])


@settings(max_examples=100, deadline=None)
@given(
    moves=st.dictionaries(st.integers(0, SMALL.duration_ticks - 1), directions, max_size=15),
    disconnect_at=st.none() | st.integers(0, 40),
    reconnect_at=st.integers(1, 15),
)
def test_replay_reproduces_the_match(
    moves: dict[int, DirectionName], disconnect_at: int | None, reconnect_at: int
) -> None:
    room = play(moves, disconnect_at, reconnect_at)
    log = room.input_log
    # DBに保存する形式へ変換して戻しても、同じログになる
    assert decode(encode_config(log.config), encode_events(log.events), 2) == log

    *_, final = replay_states(log)
    original = room.state
    assert [p.position for p in final.players] == [p.position for p in original.players]
    assert list(final.scores().values()) == list(original.scores().values())


def test_frames_rebuild_the_final_board() -> None:
    log = play({0: "down", 9: "right", 20: "down"}).input_log
    cells = [0] * (SMALL.width * SMALL.height)
    for frame in build_frames(log):
        for index, owner in frame.changed:
            cells[index] = owner
    *_, final = replay_states(log)
    assert cells == [0 if owner is None else int(owner) for owner in final.cells]


def test_rules_have_not_changed_since_this_version() -> None:
    """失敗したら、ゲームルールの挙動が変わっている. RULES_VERSION を増やして期待値を更新する."""
    d = Direction
    turns = [(1, 1, d.DOWN), (9, 2, d.UP), (30, 1, d.RIGHT), (55, 2, d.LEFT), (90, 1, d.UP)]
    turns += [(130, 1, d.LEFT), (140, 2, d.DOWN), (200, 2, d.RIGHT), (260, 1, d.DOWN)]
    log = InputLog(GameConfig(duration_seconds=20), 2, tuple(InputEvent(*t) for t in turns))
    *_, final = replay_states(log)
    board = "".join(owner or "0" for owner in final.cells)
    digest = hashlib.sha256(board.encode()).hexdigest()[:16]
    assert (judge(final).scores, digest) == ({"1": 56, "2": 46}, "bfb7bce5fd906d95")
