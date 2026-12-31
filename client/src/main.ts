import "./style.css";

import { applyState, type Board, countScores, createBoard, remainingSeconds } from "./game/board";
import { playerColor, toCss } from "./game/colors";
import { formatRatingChange } from "./game/rating";
import { createRenderer, type Renderer } from "./game/renderer";
import {
  fetchMyRanking,
  fetchRankings,
  type GuestSession,
  guestLogin,
  logout,
  type RankingEntry,
  refreshSession,
  updateNickname,
} from "./net/api";
import {
  type DirectionName,
  isDirection,
  type MatchEndedMessage,
  type MatchMode,
  type ServerMessage,
} from "./net/protocol";
import { planSession } from "./net/session";
import { reconnectDelay } from "./net/reconnect";
import { GameSocket, wsUrl } from "./net/socket";

function byId<T extends HTMLElement = HTMLElement>(id: string): T {
  const el = document.getElementById(id);
  if (el === null) throw new Error(`#${id} が見つかりません`);
  return el as T;
}

const lobbySection = byId("lobby");
const matchSection = byId("match");
const resultSection = byId("result");
const account = byId("account");
const accountName = byId("account-name");
const logoutButton = byId<HTMLButtonElement>("logout");
const form = byId<HTMLFormElement>("join-form");
const nicknameInput = byId<HTMLInputElement>("nickname");
const lobbyStatus = byId("lobby-status");
const rankingList = byId<HTMLOListElement>("ranking");
const rankingStatus = byId("ranking-status");
const timer = byId("timer");
const scoreList = byId<HTMLOListElement>("scores");
const resultTitle = byId("result-title");
const ratingChange = byId("rating-change");
const resultScores = byId<HTMLOListElement>("result-scores");
const againButton = byId<HTMLButtonElement>("again");
const gameRoot = byId("game");
const connectionStatus = byId("connection-status");

const NICKNAME_KEY = "territory-battle:nickname";
const IN_MATCH_KEY = "territory-battle:in-match";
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
  4404: "試合はすでに終了しています",
  4409: "別の画面で試合を続けています",
  4408: "時間切れになりました。もう一度お試しください",
};

let session: GuestSession | null = null; // アクセストークンはメモリ上にだけ保持する
let ratingBefore: RankingEntry | null = null;
let socket: GameSocket | null = null;
let board: Board | null = null;
let renderer: Renderer | null = null;
let matchEnded = false;
let reconnectAttempt = 0;

void initialize();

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
  void refreshRanking();
});

logoutButton.addEventListener("click", () => {
  void signOut();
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

/** ページを開いたとき、Cookieからログイン状態を復元する */
async function initialize(): Promise<void> {
  nicknameInput.value = readStorage(NICKNAME_KEY) ?? "";
  session = await refreshSession().catch(() => null);
  if (session !== null) nicknameInput.value = session.nickname;
  renderAccount();
  const restored = session;
  if (restored !== null && wasInMatch()) {
    setBusy(true);
    lobbyStatus.textContent = "試合に戻っています…";
    ratingBefore = await fetchMyRanking(restored.accessToken).catch(() => null);
    connect(restored, "resume");
  }
  await refreshRanking();
}

async function startMatch(nickname: string, mode: MatchMode): Promise<void> {
  setBusy(true);
  lobbyStatus.textContent = "ログイン中…";
  try {
    const current = await ensureSession(nickname);
    writeStorage(NICKNAME_KEY, current.nickname);
    renderAccount();
    ratingBefore = await fetchMyRanking(current.accessToken).catch(() => null);
    lobbyStatus.textContent =
      mode === "quick"
        ? "対戦相手を探しています（5秒で見つからなければBotと対戦）…"
        : "Botとの対戦を準備しています…";
    connect(current, mode);
  } catch (error) {
    lobbyStatus.textContent = error instanceof Error ? error.message : "エラーが発生しました";
    setBusy(false);
  }
}

/** 同じユーザーで遊び続けられるようにセッションを用意する（再利用 → 復元 → 新規発行の順） */
async function ensureSession(nickname: string): Promise<GuestSession> {
  let current = session;
  if (planSession(current, nickname, Date.now()) === "refresh") {
    current = await refreshSession();
  }
  if (current === null) {
    session = await guestLogin(nickname);
    return session;
  }
  if (planSession(current, nickname, Date.now()) === "rename") {
    current = await updateNickname(current.accessToken, nickname);
  }
  session = current;
  return session;
}

async function signOut(): Promise<void> {
  await logout().catch(() => undefined);
  session = null;
  renderAccount();
  lobbyStatus.textContent = "ログアウトしました。次に遊ぶときは新しいゲストユーザーになります";
  await refreshRanking();
}

function renderAccount(): void {
  account.hidden = session === null;
  // ユーザーが入力した文字列は textContent で表示する（XSS対策）
  accountName.textContent = session?.nickname ?? "";
}

function handleMessage(message: ServerMessage): void {
  switch (message.type) {
    case "match_started":
      reconnectAttempt = 0;
      connectionStatus.textContent = "";
      setInMatch(true);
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

function connect(current: GuestSession, mode: MatchMode): void {
  matchEnded = false;
  socket = new GameSocket(wsUrl(), current.accessToken, mode, {
    onMessage: handleMessage,
    onClose: handleClose,
  });
}

async function resumeMatch(): Promise<void> {
  try {
    const current =
      session !== null && Date.now() < session.expiresAt ? session : await refreshSession();
    if (current === null) {
      handleClose(4401);
      return;
    }
    session = current;
    connect(current, "resume");
  } catch {
    handleClose(1006); // オフラインなど. 次の再接続を待つ
  }
}

function handleClose(code: number): void {
  socket = null;
  if (matchEnded) {
    // サーバーは試合結果の保存とランキングへの反映を終えてから切断するので、ここで取得する
    void showRatingChange();
    return;
  }
  const delay = board === null ? null : reconnectDelay(code, reconnectAttempt);
  if (delay !== null) {
    reconnectAttempt += 1;
    connectionStatus.textContent = "接続が切れました。再接続しています…（その間はBotが操作します）";
    window.setTimeout(() => void resumeMatch(), delay);
    return;
  }
  reconnectAttempt = 0;
  connectionStatus.textContent = "";
  setInMatch(false);
  teardown();
  show(lobbySection);
  setBusy(false);
  lobbyStatus.textContent = CLOSE_MESSAGES[code] ?? `接続が切れました（コード ${code}）`;
  void refreshRanking();
}

/** 試合中かどうかをタブごとに覚えておき、再読み込みしたときに試合へ戻れるようにする */
function setInMatch(inMatch: boolean): void {
  try {
    if (inMatch) sessionStorage.setItem(IN_MATCH_KEY, "1");
    else sessionStorage.removeItem(IN_MATCH_KEY);
  } catch {
    // 使えない環境では、再読み込み後の復帰だけができなくなる
  }
}

function wasInMatch(): boolean {
  try {
    return sessionStorage.getItem(IN_MATCH_KEY) !== null;
  } catch {
    return false;
  }
}

function showResult(message: MatchEndedMessage): void {
  matchEnded = true;
  setInMatch(false);
  const finished = board;
  if (finished !== null) {
    resultTitle.textContent =
      message.winner === null ? "引き分け" : message.winner === finished.you ? "勝利！" : "敗北…";
    renderScores(resultScores, finished, message.scores);
  }
  ratingChange.textContent = "レーティングを集計中…";
  teardown();
  show(resultSection);
  againButton.focus();
}

async function showRatingChange(): Promise<void> {
  if (session === null) return;
  const after = await fetchMyRanking(session.accessToken).catch(() => null);
  ratingChange.textContent = formatRatingChange(ratingBefore, after);
}

async function refreshRanking(): Promise<void> {
  rankingStatus.textContent = "";
  try {
    const entries = await fetchRankings(10);
    renderRanking(entries);
    if (entries.length === 0) {
      rankingStatus.textContent = "まだ記録がありません。最初の1位になろう！";
    }
  } catch (error) {
    rankingList.replaceChildren();
    rankingStatus.textContent =
      error instanceof Error ? error.message : "ランキングを取得できません";
  }
}

function renderRanking(entries: RankingEntry[]): void {
  rankingList.replaceChildren(
    ...entries.map((entry) => {
      const isMe = entry.user_id === session?.userId;
      const item = document.createElement("li");
      item.classList.toggle("me", isMe);
      const rank = document.createElement("span");
      rank.className = "rank";
      rank.textContent = `${entry.rank}位`;
      const name = document.createElement("span");
      // ユーザーが入力した文字列は textContent で表示する（XSS対策）
      name.textContent = `${entry.nickname}${isMe ? "（あなた）" : ""}`;
      const rating = document.createElement("span");
      rating.className = "score";
      rating.textContent = String(entry.rating);
      item.append(rank, name, rating);
      return item;
    }),
  );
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
