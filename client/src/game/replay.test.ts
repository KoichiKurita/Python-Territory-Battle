import { describe, expect, it } from "vitest";

import { countScores } from "./board";
import { formatTime, type Replay, ReplayCursor } from "./replay";

const replay: Replay = {
  match_id: "m1",
  finished_at: "2027-01-01T00:00:00Z",
  width: 3,
  height: 1,
  tick_rate: 10,
  duration_ticks: 50,
  players: [
    { index: 1, nickname: "Ko1", is_bot: false, score: 1 },
    { index: 2, nickname: "Bot", is_bot: true, score: 2 },
  ],
  winner: 2,
  frames: [
    {
      tick: 0,
      players: [{ index: 1, x: 0, y: 0, direction: "right" }],
      changed: [
        [0, 1],
        [2, 2],
      ],
    },
    { tick: 4, players: [{ index: 1, x: 1, y: 0, direction: "right" }], changed: [[1, 1]] },
    { tick: 20, players: [{ index: 1, x: 0, y: 0, direction: "left" }], changed: [[1, 2]] },
  ],
};

describe("ReplayCursor", () => {
  it("最初は初期配置になる", () => {
    const { board } = new ReplayCursor(replay);
    expect(board.cells).toEqual([1, 0, 2]);
    expect(board.positions.get(1)?.x).toBe(0);
  });

  it("フレームの間のティックでは、直前のフレームの盤面になる", () => {
    const cursor = new ReplayCursor(replay);
    cursor.seek(19);
    expect(cursor.board.cells).toEqual([1, 1, 2]);
    expect(cursor.board.tick).toBe(19);
  });

  it("戻っても、順に再生したときと同じ盤面になる", () => {
    const cursor = new ReplayCursor(replay);
    cursor.seek(50);
    expect(countScores(cursor.board)).toEqual([1, 2]);
    cursor.seek(4);
    expect(cursor.board.cells).toEqual([1, 1, 2]);
    expect(cursor.board.positions.get(1)?.x).toBe(1);
  });

  it("範囲外の位置は、最初と最後に丸める", () => {
    const cursor = new ReplayCursor(replay);
    cursor.seek(999);
    expect(cursor.board.tick).toBe(50);
    expect(cursor.isFinished).toBe(true);
    cursor.seek(-5);
    expect(cursor.board.tick).toBe(0);
  });
});

describe("formatTime", () => {
  it("分:秒で表す", () => {
    expect(formatTime(0, 20)).toBe("0:00");
    expect(formatTime(1799, 20)).toBe("1:29");
  });
});
