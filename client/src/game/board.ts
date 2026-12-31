import type {
  MatchStartedMessage,
  PlayerInfo,
  PlayerPosition,
  StateMessage,
} from "../net/protocol";

export type BoardPlayer = Pick<PlayerInfo, "index" | "nickname" | "is_bot">;

/** クライアント側の盤面. サーバーから届く差分を反映していく. */
export interface Board {
  readonly width: number;
  readonly height: number;
  readonly you: number;
  readonly tickRate: number;
  readonly durationTicks: number;
  readonly players: readonly BoardPlayer[];
  readonly cells: number[];
  readonly positions: Map<number, PlayerPosition>;
  tick: number;
  lastSeq: number;
}

export function createBoard(message: MatchStartedMessage): Board {
  if (message.cells.length !== message.width * message.height) {
    throw new Error("盤面のサイズが不正です");
  }
  return {
    width: message.width,
    height: message.height,
    you: message.you,
    tickRate: message.tick_rate,
    durationTicks: message.duration_ticks,
    players: message.players,
    cells: [...message.cells],
    positions: new Map(),
    tick: message.tick,
    lastSeq: -1,
  };
}

/** 差分を反映する. 毎ティック呼ばれるので、オブジェクトを直接更新して負荷を抑える. */
export function applyState(board: Board, message: StateMessage): void {
  if (message.tick <= board.tick) return; // 古いティックは無視する
  applyChanges(board, message.players, message.changed);
  board.tick = message.tick;
  board.lastSeq = message.last_seq;
}

/** 色が変わったマスとプレイヤーの位置を反映する（対戦・リプレイで共通） */
export function applyChanges(
  board: Board,
  players: readonly PlayerPosition[],
  changed: readonly [number, number][],
): void {
  for (const [index, owner] of changed) {
    if (index >= 0 && index < board.cells.length) {
      board.cells[index] = owner;
    }
  }
  board.positions.clear();
  for (const p of players) {
    board.positions.set(p.index, p);
  }
}

/** プレイヤー番号順のスコア（塗ったマス数） */
export function countScores(board: Board): number[] {
  const scores = board.players.map(() => 0);
  for (const owner of board.cells) {
    if (owner > 0 && owner <= scores.length) {
      scores[owner - 1] = (scores[owner - 1] ?? 0) + 1;
    }
  }
  return scores;
}

export function remainingSeconds(board: Board): number {
  return Math.max(0, Math.ceil((board.durationTicks - board.tick) / board.tickRate));
}
