import type { GuestSession } from "./api";

/**
 * - reuse   : 今のセッションをそのまま使う
 * - rename  : 同じユーザーのままニックネームだけ変更する
 * - refresh : Cookieから復元を試みる（復元できなければ新しいゲストを発行する）
 */
export type SessionAction = "reuse" | "rename" | "refresh";

/** サーバーと同じ規則（NFKC正規化・前後の空白除去）で比較する */
export function normalizeNickname(value: string): string {
  return value.normalize("NFKC").trim();
}

export function planSession(
  session: GuestSession | null,
  nickname: string,
  now: number,
): SessionAction {
  if (session === null || now >= session.expiresAt) return "refresh";
  return session.nickname === normalizeNickname(nickname) ? "reuse" : "rename";
}
