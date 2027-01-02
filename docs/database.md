# データベース設計

```mermaid
erDiagram
    users ||--o{ match_players : "参加する"
    matches ||--|{ match_players : "含む"

    users ||--o{ refresh_tokens : "持つ"

    matches ||--o| match_replays : "再生できる"

    admins ||--o{ admin_sessions : "ログイン中"
    admins |o--o{ admin_audit_logs : "操作する"

    users {
        uuid id PK "ゲストユーザーID（JWTのsub）"
        varchar nickname "最新のニックネーム"
        int rating "Eloレーティング（初期値1500）"
        int games_played "0以上"
        int wins "0以上、games_played以下"
        timestamptz created_at
        timestamptz updated_at
    }
    matches {
        uuid id PK "ルームID"
        smallint width
        smallint height
        int duration_ticks
        smallint winner_slot "引き分けはNULL"
        timestamptz finished_at
    }
    match_players {
        uuid match_id PK, FK
        smallint slot PK "1〜4"
        uuid user_id FK "BotはNULL"
        varchar nickname "対戦時点の名前"
        boolean is_bot
        int score "0以上"
        int rating_before "BotはNULL"
        int rating_after "BotはNULL"
    }
    refresh_tokens {
        uuid id PK
        uuid user_id FK
        varchar token_hash "SHA-256（平文は保存しない）"
        timestamptz created_at
        timestamptz expires_at
        timestamptz revoked_at "使用済み・失効でセット"
    }
    match_replays {
        uuid match_id PK, FK
        smallint rules_version "ルールのバージョン"
        jsonb config "試合設定"
        jsonb events "[ティック, プレイヤー番号, 向き] の配列"
    }
    admins {
        uuid id PK
        varchar username UK
        varchar role "viewer / operator / admin"
        varchar password_hash "Argon2id"
        varchar totp_secret "暗号化して保存"
        bigint last_totp_step "使用済みコードの再利用を防ぐ"
        boolean is_active
        timestamptz created_at
    }
    admin_sessions {
        varchar token_hash PK "SHA-256（平文は保存しない）"
        uuid admin_id FK
        timestamptz created_at
        timestamptz last_seen_at "30分操作がなければ失効"
        timestamptz expires_at "ログインから8時間"
    }
    admin_audit_logs {
        bigint id PK
        timestamptz created_at
        uuid admin_id FK "CLIの操作・不明なユーザーはNULL"
        varchar username "操作した時点の名前"
        varchar action
        varchar target
        jsonb detail
        varchar ip
    }
```

## 方針

- ユーザーは、試合終了時にupsert（なければ登録、あればニックネームを更新）する。認証はDBに依存させない（ADR-0002）。
- `match_players.nickname` には対戦時点の名前を残し、あとで名前を変えても過去の記録は変わらないようにする。
- レーティングの正しい値は `users.rating` に持ち、試合ごとの増減は `match_players.rating_before / rating_after` に残す（ADR-0005）。
- CHECK制約：`slot` は1〜4、`score` は0以上、Botなら `user_id` とレーティングはNULL、人間なら必須。`wins` は0以上 `games_played` 以下。
- 制約名は命名規則（`pk_` / `fk_` / `ck_` / `ix_`）で自動的に付け、マイグレーションで扱いやすくする。
- マイグレーションはAlembicで管理する。CIでは `alembic check` でモデルとのずれを検出する。
- リフレッシュトークンはハッシュだけを保存し、使い捨てで交換する。使用済みのトークンが再び使われたら、そのユーザーのトークンをすべて失効させる（ADR-0006）。
- リプレイは入力ログだけを保存し、盤面はゲームルールで再計算する（ADR-0008）。
- 管理者はプレイヤーと別のテーブルで管理する。監査ログは、トリガーで更新と削除を禁止する（ADR-0012）。
