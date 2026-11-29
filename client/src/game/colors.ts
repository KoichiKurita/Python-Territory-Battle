// Okabe-Itoパレット（色覚の違いがあっても見分けやすい配色）
export const PLAYER_COLORS = [0x0072b2, 0xe69f00, 0x009e73, 0xcc79a7] as const;
export const EMPTY_COLOR = 0x2a3038;
export const BACKGROUND_COLOR = "#1b1f24";

export function playerColor(index: number): number {
  return PLAYER_COLORS[(index - 1) % PLAYER_COLORS.length] ?? 0xffffff;
}

export function toCss(color: number): string {
  return `#${color.toString(16).padStart(6, "0")}`;
}
