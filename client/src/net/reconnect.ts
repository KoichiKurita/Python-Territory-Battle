// 通信の問題による切断だけ再接続する（認証失敗や別画面での復帰では再接続しない）
const RETRYABLE_CODES: readonly number[] = [1001, 1005, 1006, 1011, 1012, 1013];
const DELAYS_MS: readonly number[] = [500, 1000, 2000, 4000, 8000, 8000];

/** 次の再接続までの待ち時間（ミリ秒）. 再接続しない場合は null. */
export function reconnectDelay(code: number, attempt: number): number | null {
  if (!RETRYABLE_CODES.includes(code)) return null;
  return DELAYS_MS[attempt] ?? null;
}
