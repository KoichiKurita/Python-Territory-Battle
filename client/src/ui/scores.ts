import type { Board } from "../game/board";
import { playerColor, toCss } from "../game/colors";

/** プレイヤーごとのスコア一覧を描画する（対戦・結果・リプレイで共通） */
export function renderScores(list: HTMLOListElement, board: Board, scores: number[]): void {
  list.replaceChildren(
    ...board.players.map((p) => {
      const item = document.createElement("li");
      const swatch = document.createElement("span");
      swatch.className = "swatch";
      swatch.style.backgroundColor = toCss(playerColor(p.index));
      const name = document.createElement("span");
      // ユーザーが入力した文字列は textContent で表示する（XSS対策）
      name.textContent = `${p.nickname}${p.is_bot ? "（Bot）" : ""}${p.index === board.you ? "（あなた）" : ""}`;
      const score = document.createElement("span");
      score.className = "score";
      score.textContent = String(scores[p.index - 1] ?? 0);
      item.append(swatch, name, score);
      return item;
    }),
  );
}
