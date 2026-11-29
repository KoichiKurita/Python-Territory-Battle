import { defineConfig } from "vitest/config";

export default defineConfig({
  server: {
    host: "127.0.0.1",
    port: 5173,
    // 開発時はゲームサーバーへ中継する（同じオリジンになるのでCORSが不要）
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/ws": { target: "ws://127.0.0.1:8000", ws: true },
    },
  },
  build: {
    chunkSizeWarningLimit: 1600, // Phaser本体が約1.2MBあるため
  },
  test: {
    environment: "node",
  },
});
