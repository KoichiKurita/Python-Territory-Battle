import "./style.css";

import { applyState, type Board, countScores, createBoard, remainingSeconds } from "./game/board";
import { playerColor, toCss } from "./game/colors";
import { createRenderer, type Renderer } from "./game/renderer";
import { guestLogin } from "./net/api";
import {
  type DirectionName,
  isDirection,
  type MatchEndedMessage,
  type MatchMode,
  type ServerMessage,
} from "./net/protocol";
import { GameSocket, wsUrl } from "./net/socket";

function byId<T extends HTMLElement = HTMLElement>(id: string): T {
  const el = document.getElementById(id);
  if (el === null) throw new Error(`#${id} が見つかりません`);
  return el as T;
}

const lobbySection = byId("lobby");
const matchSection = byId("match");
const resultSection = byId("result");
const form = byId<HTMLFormElement>("join-form");
const nicknameInput = byId<HTMLInputElement>("nickname");
const lobbyStatus = byId("lobby-status");
const timer = byId("timer");
const scoreList = byId<HTMLOListElement>("scores");
const resultTitle = byId("result-title");
const resultScores = byId<HTMLOListElement>("result-scores");
const againButton = byId<HTMLButtonElement>("again");
const gameRoot = byId("game");

const NICKNAME_KEY = "territory-battle:nickname";
const KEY_TO_DIRECTION: Record<string, DirectionName> = {
  ArrowUp: "up",
  KeyW: "up",
  ArrowDown: "down",
  KeyS: "down",
  ArrowLeft: "left",
  KeyA: "left",
  ArrowRight: "right",
  KeyD: "right",
};
const CLOSE_MESSAGES: Record<number, string> = {
  1013: "通信が不安定なため切断されました",
  4401: "認証に失敗しました。もう一度お試しください",
  4408: "時間切れになりました。もう一度お試しください",
};

let socket: GameSocket | null = null;
let board: Board | null = null;
let renderer: Renderer | null = null;
let matchEnded = false;

nicknameInput.value = readStorage(NICKNAME_KEY) ?? "";

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const submitter = event.submitter;
  const mode: MatchMode =
    submitter instanceof HTMLButtonElement && submitter.value === "bot" ? "bot" : "quick";
  void startMatch(nicknameInput.value, mode);
});

againButton.addEventListener("click", () => {
  show(lobbySection);
  setBusy(false);
  lobbyStatus.textContent = "";
  nicknameInput.focus();
});

window.addEventListener("keydown", (event) => {
  const direction = KEY_TO_DIRECTION[event.code];
  if (direction === undefined || socket === null || matchSection.hidden) return;
  event.preventDefault(); // 矢印キーでページがスクロールしないようにする
  socket.turn(direction);
});

for (const button of document.querySelectorAll<HTMLButtonElement>("[data-direction]")) {
  button.addEventListener("pointerdown", (event) => {
    event.preventDefault();
    const direction = button.dataset.direction;
    if (socket !== null && isDirection(direction)) socket.turn(direction);
  });
}

async function startMatch(nickname: string, mode: MatchMode): Promise<void> {
  setBusy(true);
  lobbyStatus.textContent = "ログイン中…";
  try {
    const session = await guestLogin(nickname);
    writeStorage(NICKNAME_KEY, session.nickname);
    lobbyStatus.textContent =
      mode === "quick"
        ? "対戦相手を探しています（5秒で見つからなければBotと対戦）…"
        : "Botとの対戦を準備しています…";
    matchEnded = false;
    socket = new GameSocket(wsUrl(), session.accessToken, mode, {
      onMessage: handleMessage,
      onClose: handleClose,
    });
  } catch (error) {
    lobbyStatus.textContent = error instanceof Error ? error.message : "エラーが発生しました";
    setBusy(false);
  }
}

function handleMessage(message: ServerMessage): void {
  switch (message.type) {
    case "match_started":
      board = createBoard(message);
      show(matchSection);
      renderer?.destroy();
      renderer = createRenderer(gameRoot, board);
      renderHud(board);
      return;
    case "state":
      if (board !== null) {
        applyState(board, message);
        renderHud(board);
      }
      return;
    case "match_ended":
      showResult(message);
      return;
    case "error":
      console.warn("server error:", message.code, message.message);
      return;
  }
}

function handleClose(code: number): void {
  socket = null;
  if (matchEnded) return; // 試合終了後の正常な切断
  teardown();
  show(lobbySection);
  setBusy(false);
  lobbyStatus.textContent = CLOSE_MESSAGES[code] ?? `接続が切れました（コード ${code}）`;
}

function showResult(message: MatchEndedMessage): void {
  matchEnded = true;
  const finished = board;
  if (finished !== null) {
    resultTitle.textContent =
      message.winner === null ? "引き分け" : message.winner === finished.you ? "勝利！" : "敗北…";
    renderScores(resultScores, finished, message.scores);
  }
  teardown();
  show(resultSection);
  againButton.focus();
}

function renderHud(current: Board): void {
  timer.textContent = String(remainingSeconds(current));
  renderScores(scoreList, current, countScores(current));
}

function renderScores(list: HTMLOListElement, current: Board, scores: number[]): void {
  list.replaceChildren(
    ...current.players.map((p) => {
      const item = document.createElement("li");
      const swatch = document.createElement("span");
      swatch.className = "swatch";
      swatch.style.backgroundColor = toCss(playerColor(p.index));
      const name = document.createElement("span");
      // ユーザーが入力した文字列は textContent で表示する（XSS対策）
      name.textContent = `${p.nickname}${p.is_bot ? "（Bot）" : ""}${p.index === current.you ? "（あなた）" : ""}`;
      const score = document.createElement("span");
      score.className = "score";
      score.textContent = String(scores[p.index - 1] ?? 0);
      item.append(swatch, name, score);
      return item;
    }),
  );
}

function teardown(): void {
  renderer?.destroy();
  renderer = null;
  board = null;
}

function show(section: HTMLElement): void {
  for (const s of [lobbySection, matchSection, resultSection]) {
    s.hidden = s !== section;
  }
}

function setBusy(busy: boolean): void {
  for (const el of form.querySelectorAll<HTMLInputElement | HTMLButtonElement>("input, button")) {
    el.disabled = busy;
  }
}

function readStorage(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null; // プライベートブラウズなどで使えない場合
  }
}

function writeStorage(key: string, value: string): void {
  try {
    localStorage.setItem(key, value);
  } catch {
    // 保存できなくてもゲームは続けられる
  }
}
