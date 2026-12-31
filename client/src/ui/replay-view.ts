import { countScores } from "../game/board";
import { createRenderer } from "../game/renderer";
import { formatTime, type Replay, ReplayCursor } from "../game/replay";
import { fetchReplay } from "../net/api";
import { byId } from "./dom";
import { renderScores } from "./scores";

const REPLAY_PARAM = "replay";

export function replayUrl(matchId: string): string {
  return `/?${REPLAY_PARAM}=${encodeURIComponent(matchId)}`;
}

/** 今のURLがリプレイなら、その試合IDを返す */
export function requestedReplay(): string | null {
  return new URLSearchParams(location.search).get(REPLAY_PARAM);
}

export async function openReplay(matchId: string): Promise<void> {
  const status = byId("replay-status");
  status.textContent = "リプレイを読み込んでいます…";
  try {
    const replay = await fetchReplay(matchId);
    byId("replay-player").hidden = false;
    status.textContent = describeResult(replay);
    startPlayer(replay);
  } catch (error) {
    status.textContent = error instanceof Error ? error.message : "リプレイを取得できません";
  }
}

function describeResult(replay: Replay): string {
  const date = new Date(replay.finished_at).toLocaleString("ja-JP");
  const winner = replay.players.find((p) => p.index === replay.winner);
  return `${date} の試合・${winner === undefined ? "引き分け" : `勝者：${winner.nickname}`}`;
}

function startPlayer(replay: Replay): void {
  const seekBar = byId<HTMLInputElement>("replay-seek");
  const toggle = byId<HTMLButtonElement>("replay-toggle");
  const speed = byId<HTMLSelectElement>("replay-speed");
  const time = byId("replay-time");
  const scores = byId<HTMLOListElement>("replay-scores");
  const copy = byId<HTMLButtonElement>("replay-copy");

  const cursor = new ReplayCursor(replay);
  const { board } = cursor;
  createRenderer(byId("replay-game"), board);
  seekBar.max = String(board.durationTicks);

  let playing = true;
  let position = 0; // 小数を含む再生位置（ティック）
  let previous = performance.now();

  const render = (): void => {
    const label = `${formatTime(board.tick, board.tickRate)} / ${formatTime(board.durationTicks, board.tickRate)}`;
    time.textContent = label;
    seekBar.value = String(board.tick);
    seekBar.setAttribute("aria-valuetext", label);
    toggle.textContent = playing ? "一時停止" : cursor.isFinished ? "最初から再生" : "再生";
    renderScores(scores, board, countScores(board));
  };

  const loop = (now: number): void => {
    const elapsed = now - previous;
    previous = now;
    if (playing) {
      position += (elapsed / 1000) * board.tickRate * Number(speed.value);
      const before = board.tick;
      cursor.seek(position);
      if (cursor.isFinished) playing = false;
      if (board.tick !== before) render();
    }
    requestAnimationFrame(loop);
  };

  toggle.addEventListener("click", () => {
    if (!playing && cursor.isFinished) {
      position = 0;
      cursor.seek(0);
    }
    playing = !playing;
    render();
  });

  seekBar.addEventListener("input", () => {
    position = Number(seekBar.value);
    cursor.seek(position);
    if (cursor.isFinished) playing = false;
    render();
  });

  copy.addEventListener("click", () => {
    navigator.clipboard.writeText(location.href).then(
      () => (copy.textContent = "コピーしました"),
      () => (copy.textContent = "コピーできませんでした"),
    );
  });

  render();
  requestAnimationFrame(loop);
}
