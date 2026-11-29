export interface GuestSession {
  accessToken: string;
  userId: string;
  nickname: string;
  expiresAt: number; // この時刻（ミリ秒）より前なら再利用できる
}

export interface RankingEntry {
  rank: number;
  user_id: string;
  nickname: string;
  rating: number;
}

interface GuestLoginResponse {
  access_token: string;
  expires_in: number;
  user: { id: string; nickname: string };
}

const EXPIRY_MARGIN_SECONDS = 60; // 期限ぎりぎりのトークンは使わない

/** ゲストユーザーを発行する. トークンは呼び出し側でメモリ上にだけ保持する. */
export async function guestLogin(nickname: string): Promise<GuestSession> {
  const res = await fetch("/api/auth/guest", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ nickname }),
  });
  if (res.status === 422) {
    throw new Error("ニックネームは1〜16文字で入力してください（改行などの制御文字は使えません）");
  }
  if (!res.ok) {
    throw new Error(`ログインに失敗しました（${res.status}）`);
  }
  const body = (await res.json()) as GuestLoginResponse;
  return {
    accessToken: body.access_token,
    userId: body.user.id,
    nickname: body.user.nickname,
    expiresAt: Date.now() + (body.expires_in - EXPIRY_MARGIN_SECONDS) * 1000,
  };
}

export async function fetchRankings(limit = 10): Promise<RankingEntry[]> {
  const res = await fetch(`/api/rankings?limit=${limit}`);
  if (!res.ok) {
    throw new Error(`ランキングを取得できません（${res.status}）`);
  }
  return ((await res.json()) as { entries: RankingEntry[] }).entries;
}

/** 自分の順位. まだ1試合も終えていなければ null. */
export async function fetchMyRanking(token: string): Promise<RankingEntry | null> {
  const res = await fetch("/api/rankings/me", {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) {
    throw new Error(`順位を取得できません（${res.status}）`);
  }
  return ((await res.json()) as { entry: RankingEntry | null }).entry;
}
