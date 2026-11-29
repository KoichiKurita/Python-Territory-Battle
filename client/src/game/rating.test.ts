import { describe, expect, it } from "vitest";

import type { RankingEntry } from "../net/api";
import { formatRatingChange } from "./rating";

function entry(rating: number, rank: number): RankingEntry {
  return { rank, user_id: "u1", nickname: "Ko1", rating };
}

describe("formatRatingChange", () => {
  it("上がったときは + を付ける", () => {
    expect(formatRatingChange(entry(1500, 5), entry(1516, 3))).toBe(
      "レーティング 1500 → 1516（+16）・3位",
    );
  });

  it("下がったときは - を付ける", () => {
    expect(formatRatingChange(entry(1500, 3), entry(1488, 4))).toBe(
      "レーティング 1500 → 1488（-12）・4位",
    );
  });

  it("変わらないときは ±0", () => {
    expect(formatRatingChange(entry(1500, 2), entry(1500, 2))).toContain("（±0）");
  });

  it("初めての試合は初登録と表示する", () => {
    expect(formatRatingChange(null, entry(1508, 1))).toBe("レーティング 1508（初登録）・1位");
  });

  it("取得できなかったときは集計中と表示する", () => {
    expect(formatRatingChange(entry(1500, 1), null)).toContain("集計中");
  });
});
