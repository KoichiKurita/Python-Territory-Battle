# Python-Territory-Battle

ブラウザで遊べる2〜4人対戦のリアルタイム陣取りゲームです。
サーバー権威型のゲームサーバーを Python（FastAPI + WebSocket）で実装し、運営に必要な監視・セキュリティ・自動デプロイまで含めて「運営できるゲーム」を目指しています。

## ▶ プレイする

**https://ik1-326-23350.vs.sakura.ne.jp**

ニックネームを入れて「Botと対戦」を押すと、一人でもすぐに遊べます。
人間同士の対戦は、通常のウィンドウとシークレットウィンドウを1つずつ開き、5秒以内に両方で「クイック対戦」を押すと試せます。

## 特徴

- **サーバー権威型のリアルタイム対戦**：20Hzのティックループ。入力はシーケンス番号とレート制限で検証し、盤面は差分だけを配信する
- **純粋関数のドメイン層**：ゲームのルールは `step(state, inputs) -> state` の決定論的な関数。Hypothesisによるプロパティベーステストで不変条件を検証している（[ADR-0001](docs/adr/0001-pure-domain-layer.md)）
- **Bot・マッチング**：レートの近い相手と組み、許容する差を待ち時間に応じて広げる。5秒以内に見つからなければBotと対戦する（[ADR-0009](docs/adr/0009-rating-based-matchmaking.md)）。切断中はBotが代わりに操作し、再接続すると試合に戻れる（[ADR-0007](docs/adr/0007-reconnect.md)）
- **リプレイ**：盤面ではなく入力ログだけ（1試合あたり約1.3KB）を保存し、決定論的なドメイン層で再現する。URLで共有できる（[ADR-0008](docs/adr/0008-replay-from-input-log.md)）
- **Eloレーティングとランキング**：試合結果と同じトランザクションで更新し、Redisの Sorted Set で順位を出す。RedisはDBから作り直せる（[ADR-0005](docs/adr/0005-rating-and-leaderboard.md)）
- **セキュリティ**：リフレッシュトークンの使い捨て交換と再利用検知（[ADR-0006](docs/adr/0006-refresh-token-rotation.md)）、認証APIのレート制限（[ADR-0010](docs/adr/0010-rate-limit.md)）、JWTのアルゴリズムを固定（alg: none 攻撃をテストで確認）、ニックネームの正規化と制御文字の拒否、CSP・HSTS、SSHは鍵のみ、秘密情報はリポジトリに置かない
- **管理者の認証と監査ログ**：Argon2idと2要素認証（TOTP）、3段階の権限、すぐに失効できるサーバー側セッション。操作の記録はDBのトリガーで追記専用にしている（[ADR-0012](docs/adr/0012-admin-auth-and-audit-log.md)）
- **マスターデータ**：企画職がCSVを編集し、`make master` が誤りを行番号と直し方付きで報告する。検証を通ったデータだけが反映される（[手順書](docs/master-data.md)・[ADR-0011](docs/adr/0011-master-data-pipeline.md)）
- **運用**：CI（ruff / mypy strict / pytest / Vitest / alembic check）、Dependabot、main へのマージで自動デプロイ、ヘルスチェック、毎日のバックアップ

## 構成

```mermaid
flowchart LR
    Browser["ブラウザ<br/>TypeScript + Phaser"]
    subgraph VPS["さくらのVPS（Docker Compose）"]
        Caddy["Caddy<br/>HTTPS・静的配信"]
        Server["FastAPI ゲームサーバー<br/>ルーム・ティックループ・Bot"]
        PG[("PostgreSQL<br/>試合結果・レーティング")]
        Redis[("Redis<br/>ランキング")]
    end
    GHA["GitHub Actions"]

    Browser -- "HTTPS / WSS" --> Caddy
    Caddy -- "/api, /ws" --> Server
    Server --> PG
    Server --> Redis
    GHA -. "GHCR → SSHでデプロイ" .-> VPS
```

## 技術スタック

| 領域 | 技術 |
| --- | --- |
| ゲームサーバー | Python 3.14 / FastAPI / WebSocket / asyncio |
| データ | PostgreSQL（SQLAlchemy 2.0・Alembic）/ Redis |
| クライアント | TypeScript / Phaser 3 / Vite |
| 品質 | ruff / mypy (strict) / pytest / Hypothesis / Vitest / pre-commit |
| インフラ | Docker Compose / Caddy / さくらのVPS（Ubuntu 24.04）/ GitHub Actions / GHCR |

## ロードマップ

- [x] Phase0: 開発環境構築
- [x] Phase1: MVP（1対1対戦・Bot・ランキング）
- [x] Phase2: マッチメイキング・リプレイ・再接続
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

- [ゲームルール](docs/game-rules.md) / [通信プロトコル](docs/protocol.md) / [データベース設計](docs/database.md)
- [設計判断の一覧（ADR）](docs/adr) / [マスターデータの編集手順](docs/master-data.md)
- [運用手順書](docs/operations/runbook.md) / [開発ルール](CONTRIBUTING.md) / [セキュリティポリシー](SECURITY.md)

## ライセンス

[MIT](LICENSE)
