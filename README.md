# Python-Territory-Battle

ブラウザで遊べる2〜4人対戦のリアルタイム陣取りゲームです。
サーバー権威型のゲームサーバーを Python（FastAPI + WebSocket）で実装し、運営ツール・監視・負荷試験まで含めて「運営できるゲーム」を目指します。

> 🚧 開発中（Phase0: 開発環境構築）

## 技術スタック（予定）

| 領域 | 技術 |
| --- | --- |
| ゲームサーバー | Python 3.14 / FastAPI / WebSocket / asyncio |
| データ | PostgreSQL / Redis |
| クライアント | TypeScript / Phaser |
| 品質 | ruff / mypy (strict) / pytest / pre-commit / GitHub Actions |
| インフラ | Docker / AWS (ECS Fargate) / Terraform |
| 監視 | OpenTelemetry / Prometheus / Grafana / Sentry |

## ロードマップ

- [ ] Phase0: 開発環境構築
- [ ] Phase1: MVP（1対1対戦・Bot・ランキング）
- [ ] Phase2: マッチメイキング・リプレイ・再接続
- [ ] Phase3: 運営機能（管理画面・ガチャ・マスターデータ）
- [ ] Phase4: 非機能（監視・負荷試験・IaC）

## 開発環境のセットアップ

```bash
cp .env.example .env
make up               # PostgreSQL・Redisを起動
make migrate          # DBのテーブルを最新の状態にする
make client-install   # クライアントの依存パッケージを入れる（初回のみ）
make dev              # ゲームサーバー  http://127.0.0.1:8000/docs
make client-dev       # クライアント    http://127.0.0.1:5173 （別ターミナル）
make check            # lint・型チェック・テスト（サーバー＋クライアント）
make down             # 停止
```

## ドキュメント

- [開発ルール（ブランチ戦略・コミット規約）](CONTRIBUTING.md)
- [セキュリティポリシー](SECURITY.md)

## ライセンス

[MIT](LICENSE)
