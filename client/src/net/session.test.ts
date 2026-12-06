import { describe, expect, it } from "vitest";

import type { GuestSession } from "./api";
import { planSession } from "./session";

const session: GuestSession = { accessToken: "t", userId: "u1", nickname: "Ko1", expiresAt: 1000 };

describe("planSession", () => {
  it("有効なセッションで名前が同じなら再利用する", () => {
    expect(planSession(session, "Ko1", 0)).toBe("reuse");
  });

  it("全角や前後の空白はサーバーと同じく正規化して比較する", () => {
    expect(planSession(session, "  Ｋｏ１ ", 0)).toBe("reuse");
  });

  it("名前が違えば、同じユーザーのまま名前を変える", () => {
    expect(planSession(session, "Ko2", 0)).toBe("rename");
  });

  it("アクセストークンの期限が切れていればリフレッシュする", () => {
    expect(planSession(session, "Ko1", 1000)).toBe("refresh");
  });

  it("セッションがなければCookieからの復元を試みる", () => {
    expect(planSession(null, "Ko1", 0)).toBe("refresh");
  });
});
