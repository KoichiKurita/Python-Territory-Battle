# データベース設計

```mermaid
erDiagram
    users ||--o{ match_players : "参加する"
    matches ||--|{ match_players : "含む"

    users {
        uuid id PK "ゲストユーザーID（JWTのsub）"
        varchar nickname "最新のニックネーム"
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
    }
```

## 方針

- ユーザーは、試合終了時にupsert（なければ登録、あればニックネームを更新）する。認証はDBに依存させない（ADR-0002）。
- `match_players.nickname` には対戦時点の名前を残し、あとで名前を変えても過去の記録は変わらないようにする。
- CHECK制約：`slot` は1〜4、`score` は0以上、Botなら `user_id` はNULL・人間なら必須。
- 制約名は命名規則（`pk_` / `fk_` / `ck_` / `ix_`）で自動的に付け、マイグレーションで扱いやすくする。
- マイグレーションはAlembicで管理する。CIでは `alembic check` でモデルとのずれを検出する。
