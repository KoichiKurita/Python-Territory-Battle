import type { PlayerPosition } from "../net/protocol";
import type { Board, BoardPlayer } from "./board";
import { applyChanges } from "./board";

export interface ReplayFrame {
  tick: number;
  players: PlayerPosition[];
  changed: [number, number][];
}

export interface Replay {
  match_id: string;
  finished_at: string;
  width: number;
  height: number;
  tick_rate: number;
  duration_ticks: number;
  players: (BoardPlayer & { score: number })[];
  winner: number | null;
  frames: ReplayFrame[]; // 何かが変わったティックだけ. 先頭は初期配置
}

/** リプレイの再生位置. seek で任意のティックの盤面を作る（描画からは独立） */
export class ReplayCursor {
  readonly board: Board;
  private readonly frames: readonly ReplayFrame[];
  private next = 0; // 次に反映するフレーム

  constructor(replay: Replay) {
    this.frames = replay.frames;
    this.board = {
      width: replay.width,
      height: replay.height,
      you: 0, // 観戦なので「あなた」はいない
      tickRate: replay.tick_rate,
      durationTicks: replay.duration_ticks,
      players: replay.players,
      cells: new Array<number>(replay.width * replay.height).fill(0),
      positions: new Map(),
      tick: 0,
      lastSeq: -1,
    };
    this.seek(0);
  }

  get isFinished(): boolean {
    return this.board.tick >= this.board.durationTicks;
  }

  /** 差分は前にしか進められないため、戻るときは最初から反映し直す */
  seek(target: number): void {
    const { board } = this;
    const tick = Math.min(Math.max(0, Math.floor(target)), board.durationTicks);
    if (tick < board.tick) {
      board.cells.fill(0);
      this.next = 0;
    }
    for (;;) {
      const frame = this.frames[this.next];
      if (frame === undefined || frame.tick > tick) break;
      applyChanges(board, frame.players, frame.changed);
      this.next += 1;
    }
    board.tick = tick;
  }
}

export function formatTime(ticks: number, tickRate: number): string {
  const seconds = Math.floor(ticks / tickRate);
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}
