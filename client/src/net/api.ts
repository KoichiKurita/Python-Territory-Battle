import type { Replay } from "../game/replay";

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

interface TokenResponseBody {
  access_token: string;
  expires_in: number;
  user: { id: string; nickname: string };
}

const EXPIRY_MARGIN_SECONDS = 60; // 期限ぎりぎりのトークンは使わない
const NICKNAME_ERROR =
  "ニックネームは1〜16文字で入力してください（改行などの制御文字は使えません）";

/** レート制限（429）なら、待つ秒数を伝えるエラーを投げる */
function rejectIfRateLimited(res: Response): void {
  if (res.status !== 429) return;
  const seconds = res.headers.get("Retry-After") ?? "60";
  throw new Error(`アクセスが集中しています。${seconds}秒ほど待ってからお試しください`);
}

function toSession(body: TokenResponseBody): GuestSession {
  return {
    accessToken: body.access_token,
    userId: body.user.id,
    nickname: body.user.nickname,
    expiresAt: Date.now() + (body.expires_in - EXPIRY_MARGIN_SECONDS) * 1000,
  };
}

/** 新しいゲストユーザーを発行する. リフレッシュトークンはHttpOnly Cookieでブラウザが保持する. */
export async function guestLogin(nickname: string): Promise<GuestSession> {
  const res = await fetch("/api/auth/guest", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ nickname }),
  });
  if (res.status === 422) throw new Error(NICKNAME_ERROR);
  rejectIfRateLimited(res);
  if (!res.ok) throw new Error(`ログインに失敗しました（${res.status}）`);
  return toSession((await res.json()) as TokenResponseBody);
}

/** Cookieのリフレッシュトークンでログイン状態を復元する. 復元できなければ null. */
export async function refreshSession(): Promise<GuestSession | null> {
  const run = async (): Promise<GuestSession | null> => {
    const res = await fetch("/api/auth/refresh", { method: "POST" });
    if (res.status === 401) return null;
    rejectIfRateLimited(res);
    if (!res.ok) throw new Error(`ログイン状態を確認できません（${res.status}）`);
    return toSession((await res.json()) as TokenResponseBody);
  };
  // 複数のタブが同時に同じトークンを使うと「再利用」と判定されるため、タブ間で1つずつ実行する
  return navigator.locks ? navigator.locks.request("tb-refresh", run) : run();
}

/** ニックネームを変更する（同じユーザーのまま. レーティングは引き継がれる）. */
export async function updateNickname(token: string, nickname: string): Promise<GuestSession> {
  const res = await fetch("/api/me", {
    method: "PATCH",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify({ nickname }),
  });
  if (res.status === 422) throw new Error(NICKNAME_ERROR);
  if (!res.ok) throw new Error(`ニックネームを変更できません（${res.status}）`);
  return toSession((await res.json()) as TokenResponseBody);
}

export async function logout(): Promise<void> {
  await fetch("/api/auth/logout", { method: "POST" });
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


export async function fetchReplay(matchId: string): Promise<Replay> {
  const res = await fetch(`/api/replays/${encodeURIComponent(matchId)}`);
  if (res.status === 404 || res.status === 422) throw new Error("リプレイが見つかりません");
  if (res.status === 410) throw new Error("ゲームのルールが変わったため、この試合は再生できません");
  if (!res.ok) throw new Error(`リプレイを取得できません（${res.status}）`);
  return (await res.json()) as Replay;
}
