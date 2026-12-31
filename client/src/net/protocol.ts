/** サーバーとやり取りするメッセージの型. 仕様: docs/protocol.md */

export type DirectionName = "up" | "down" | "left" | "right";
export type MatchMode = "quick" | "bot" | "resume";

const DIRECTIONS: readonly string[] = ["up", "down", "left", "right"];

export function isDirection(value: unknown): value is DirectionName {
  return typeof value === "string" && DIRECTIONS.includes(value);
}

// ---- クライアント → サーバー ----
export type ClientMessage =
  | { type: "auth"; token: string }
  | { type: "join"; mode: MatchMode }
  | { type: "input"; seq: number; direction: DirectionName };

// ---- サーバー → クライアント ----
export interface PlayerInfo {
  index: number;
  player_id: string;
  nickname: string;
  is_bot: boolean;
}

export interface PlayerPosition {
  index: number;
  x: number;
  y: number;
  direction: DirectionName;
}

export interface MatchStartedMessage {
  type: "match_started";
  room_id: string;
  you: number;
  width: number;
  height: number;
  tick_rate: number;
  duration_ticks: number;
  tick: number;
  players: PlayerInfo[];
  cells: number[];
}

export interface StateMessage {
  type: "state";
  tick: number;
  players: PlayerPosition[];
  changed: [number, number][];
  last_seq: number;
}

export interface MatchEndedMessage {
  type: "match_ended";
  scores: number[];
  winner: number | null;
}

export interface ErrorMessage {
  type: "error";
  code: string;
  message: string;
}

export type ServerMessage = MatchStartedMessage | StateMessage | MatchEndedMessage | ErrorMessage;
