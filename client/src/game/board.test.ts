import { describe, expect, it } from "vitest";

import type { MatchStartedMessage, StateMessage } from "../net/protocol";
import { applyState, countScores, createBoard, remainingSeconds } from "./board";

const started: MatchStartedMessage = {
  type: "match_started",
  room_id: "room-1",
  you: 1,
  width: 3,
  height: 2,
  tick_rate: 10,
  duration_ticks: 50,
  tick: 0,
  players: [
    { index: 1, player_id: "a", nickname: "Ko1", is_bot: false },
    { index: 2, player_id: "b", nickname: "Bot", is_bot: true },
  ],
  cells: [1, 0, 0, 0, 0, 2],
};

function state(tick: number, changed: [number, number][]): StateMessage {
  return {
    type: "state",
    tick,
    players: [{ index: 1, x: 1, y: 0, direction: "right" }],
    changed,
    last_seq: tick - 1,
  };
}

describe("board", () => {
  it("初期盤面からスコアを数える", () => {
    expect(countScores(createBoard(started))).toEqual([1, 1]);
  });

  it("受け取ったメッセージの配列を書き換えない", () => {
    const board = createBoard(started);
    applyState(board, state(1, [[1, 1]]));
    expect(started.cells).toEqual([1, 0, 0, 0, 0, 2]);
  });

  it("差分だけを反映し、位置と処理済みの入力番号を更新する", () => {
    const board = createBoard(started);
    applyState(board, state(1, [[1, 1]]));
    expect(board.cells).toEqual([1, 1, 0, 0, 0, 2]);
    expect(board.positions.get(1)?.x).toBe(1);
    expect(board.lastSeq).toBe(0);
    expect(countScores(board)).toEqual([2, 1]);
  });

  it("古いティックと範囲外の差分は無視する", () => {
    const board = createBoard(started);
    applyState(board, state(2, [[99, 1]]));
    applyState(board, state(1, [[2, 2]]));
    expect(board.cells).toEqual([1, 0, 0, 0, 0, 2]);
    expect(board.tick).toBe(2);
  });

  it("残り秒数を切り上げで返す", () => {
    const board = createBoard(started);
    expect(remainingSeconds(board)).toBe(5);
    applyState(board, state(41, []));
    expect(remainingSeconds(board)).toBe(1);
  });

  it("盤面サイズが合わなければエラーにする", () => {
    expect(() => createBoard({ ...started, cells: [0] })).toThrow("盤面のサイズ");
  });
});
