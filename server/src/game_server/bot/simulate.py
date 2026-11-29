"""Bot同士の対戦をシミュレーションして結果を表示する（動作確認用）.

使い方: make simulate
"""

from collections.abc import Sequence

from game_server.bot.rule_based import choose_direction
from game_server.domain import GameConfig, GameState, PlayerId, Position, judge, new_game, step

_SYMBOLS = "ABCD"


def run_match(player_ids: Sequence[PlayerId], config: GameConfig | None = None) -> GameState:
    """全員がBotの試合を最後まで進める."""
    state = new_game(player_ids, config)
    while not state.is_finished:
        inputs = {pid: choose_direction(state, pid) for pid in player_ids}
        state = step(state, inputs)
    return state


def render(state: GameState) -> str:
    """盤面を文字で表す. 大文字=プレイヤーの現在地、小文字=塗ったマス、.=空き."""
    symbols = {p.player_id: _SYMBOLS[i] for i, p in enumerate(state.players)}
    heads = {p.position: symbols[p.player_id] for p in state.players}
    rows: list[str] = []
    for y in range(state.config.height):
        row = ""
        for x in range(state.config.width):
            pos = Position(x, y)
            owner = state.owner_at(pos)
            if pos in heads:
                row += heads[pos]
            elif owner is None:
                row += "."
            else:
                row += symbols[owner].lower()
        rows.append(row)
    return "\n".join(rows)


def main() -> None:
    players = [PlayerId("bot-1"), PlayerId("bot-2")]
    state = run_match(players)
    result = judge(state)
    print(render(state))
    print(f"scores: {dict(result.scores)}")
    print(f"winner: {result.winner or 'draw'}")


if __name__ == "__main__":
    main()
