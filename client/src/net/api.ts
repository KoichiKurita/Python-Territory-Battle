export interface GuestSession {
  accessToken: string;
  nickname: string;
}

interface GuestLoginResponse {
  access_token: string;
  user: { nickname: string };
}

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
  return { accessToken: body.access_token, nickname: body.user.nickname };
}
