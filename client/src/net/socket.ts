import type { ClientMessage, DirectionName, MatchMode, ServerMessage } from "./protocol";

export interface SocketHandlers {
  onMessage: (message: ServerMessage) => void;
  onClose: (code: number, reason: string) => void;
}

/** 対戦用WebSocket. 接続直後に auth → join を送り、入力には連番（seq）を付ける. */
export class GameSocket {
  private readonly ws: WebSocket;
  private seq = 0;
  private lastDirection: DirectionName | null = null;

  constructor(url: string, token: string, mode: MatchMode, handlers: SocketHandlers) {
    this.ws = new WebSocket(url);
    this.ws.addEventListener("open", () => {
      // トークンはURLに載せず、最初のメッセージで送る
      this.send({ type: "auth", token });
      this.send({ type: "join", mode });
    });
    this.ws.addEventListener("message", (event) => {
      if (typeof event.data === "string") {
        handlers.onMessage(JSON.parse(event.data) as ServerMessage);
      }
    });
    this.ws.addEventListener("close", (event) => handlers.onClose(event.code, event.reason));
  }

  /** 向きを変える. 同じ向きの連打は送らない（サーバーのレート制限に配慮）. */
  turn(direction: DirectionName): void {
    if (direction === this.lastDirection) return;
    this.lastDirection = direction;
    this.send({ type: "input", seq: this.seq++, direction });
  }

  close(): void {
    this.ws.close(1000);
  }

  private send(message: ClientMessage): void {
    if (this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(message));
    }
  }
}

/** 今開いているページと同じホストのWebSocket URLを返す（https なら wss） */
export function wsUrl(path = "/ws/play"): string {
  const protocol = location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${location.host}${path}`;
}
