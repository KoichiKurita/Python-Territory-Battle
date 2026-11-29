import { AUTO, Game, Scale, Scene } from "phaser";
import type { GameObjects } from "phaser";

import type { Board } from "./board";
import { BACKGROUND_COLOR, EMPTY_COLOR, playerColor } from "./colors";

const CELL = 24; // 1マスのピクセル数

export interface Renderer {
  destroy(): void;
}

/** 盤面を毎フレーム描画するシーン. 状態は Board を参照するだけで、変更しない. */
class BoardScene extends Scene {
  private readonly board: Board;
  private graphics: GameObjects.Graphics | null = null;

  constructor(board: Board) {
    super({ key: "board" });
    this.board = board;
  }

  create(): void {
    this.graphics = this.add.graphics();
  }

  update(): void {
    const g = this.graphics;
    if (g === null) return;
    const { board } = this;
    g.clear();

    for (let i = 0; i < board.cells.length; i++) {
      const owner = board.cells[i] ?? 0;
      const x = (i % board.width) * CELL;
      const y = Math.floor(i / board.width) * CELL;
      g.fillStyle(owner === 0 ? EMPTY_COLOR : playerColor(owner), owner === 0 ? 1 : 0.45);
      g.fillRect(x + 1, y + 1, CELL - 2, CELL - 2);
    }

    for (const p of board.positions.values()) {
      const x = p.x * CELL;
      const y = p.y * CELL;
      g.fillStyle(playerColor(p.index), 1);
      g.fillRect(x + 3, y + 3, CELL - 6, CELL - 6);
      if (p.index === board.you) {
        // 色だけに頼らず、自分を白枠でも見分けられるようにする
        g.lineStyle(3, 0xffffff, 1);
        g.strokeRect(x + 2, y + 2, CELL - 4, CELL - 4);
      }
    }
  }
}

export function createRenderer(parent: HTMLElement, board: Board): Renderer {
  const game = new Game({
    type: AUTO,
    parent,
    width: board.width * CELL,
    height: board.height * CELL,
    backgroundColor: BACKGROUND_COLOR,
    scale: { mode: Scale.FIT, autoCenter: Scale.CENTER_HORIZONTALLY },
    scene: [new BoardScene(board)],
    banner: false,
  });
  return { destroy: () => game.destroy(true) };
}
