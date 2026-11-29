# WebSocketプロトコル

すべてのメッセージはJSON形式で、`type` フィールドで種類を見分ける。
未定義のフィールドや範囲外の値を含むメッセージは拒否する。

## クライアント → サーバー

| type | フィールド | 説明 |
| --- | --- | --- |
| `auth` | `token` | 接続直後に必ず送る。`/api/auth/guest` で取得したアクセストークン |
| `join` | `mode`: `quick` \| `bot` | `quick`：対戦相手を待ち、見つからなければBotと対戦する。`bot`：すぐにBotと対戦する |
| `input` | `seq`（0以上の整数）, `direction`: `up` \| `down` \| `left` \| `right` | 向きを変える。`seq` は送るたびに増やす |

## サーバー → クライアント

| type | 主なフィールド | 説明 |
| --- | --- | --- |
| `match_started` | `room_id`, `you`, `width`, `height`, `tick_rate`, `duration_ticks`, `players`, `cells` | 試合開始。`cells` は盤面全体（0＝空き、1以上＝プレイヤー番号） |
| `state` | `tick`, `players`, `changed`, `last_seq` | 毎ティック送る。`changed` は色が変わったマスだけの `[マス番号, 所有者番号]` の配列 |
| `match_ended` | `scores`, `winner` | 試合終了。`winner` は引き分けなら `null` |
| `error` | `code`, `message` | エラー通知 |

## 入力の扱い

- 前回以下の `seq` を持つ入力は、古い入力・再送とみなして捨てる。
- 1秒あたりの入力回数を超えた分は捨てる（既定は15回）。
- `last_seq` は、サーバーが処理した自分の最後の `seq`。クライアントはこれを使って予測の補正ができる。
- 切断したプレイヤーは、試合が終わるまでBotが代わりに操作する。
