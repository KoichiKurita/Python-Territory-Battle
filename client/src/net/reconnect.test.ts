import { describe, expect, it } from "vitest";

import { reconnectDelay } from "./reconnect";

describe("reconnectDelay", () => {
  it("通信の切断では、待ち時間を延ばしながら再接続する", () => {
    expect([0, 1, 2].map((n) => reconnectDelay(1006, n))).toEqual([500, 1000, 2000]);
  });

  it("上限の回数に達したらあきらめる", () => {
    expect(reconnectDelay(1006, 6)).toBeNull();
  });

  it.each([1008, 4401, 4404, 4409])("コード %i では再接続しない", (code) => {
    expect(reconnectDelay(code, 0)).toBeNull();
  });
});
