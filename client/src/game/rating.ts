import type { RankingEntry } from "../net/api";

/** 試合前後の自分のランキング情報から、結果画面に表示する文言を作る */
export function formatRatingChange(
  before: RankingEntry | null,
  after: RankingEntry | null,
): string {
  if (after === null) {
    return "ランキングは集計中です。しばらくしてからロビーで確認してください";
  }
  if (before === null) {
    return `レーティング ${after.rating}（初登録）・${after.rank}位`;
  }
  const delta = after.rating - before.rating;
  const sign = delta > 0 ? `+${delta}` : delta < 0 ? `${delta}` : "±0";
  return `レーティング ${before.rating} → ${after.rating}（${sign}）・${after.rank}位`;
}
