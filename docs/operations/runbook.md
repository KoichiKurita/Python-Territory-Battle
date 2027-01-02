# 運用手順書

## 本番環境

| 項目 | 内容 |
| --- | --- |
| URL | https://ik1-326-23350.vs.sakura.ne.jp |
| サーバー | さくらのVPS 1G（石狩）/ Ubuntu 24.04 LTS |
| 構成 | Docker Compose（web=Caddy / server / postgres / redis）。公開ポートは80・443のみ |
| 配置 | `/opt/territory-battle`（compose.prod.yml, deploy.sh, .env） |

## サーバーの初期設定（実施済み）

1. パッケージ更新、タイムゾーン、スワップ1GB（`vm.swappiness=10`）
2. unattended-upgrades（セキュリティ更新の自動適用）、fail2ban（sshd）
3. ufw：OpenSSH・80・443のみ許可（さくらのパケットフィルターと二重）
4. sshd：`/etc/ssh/sshd_config.d/00-hardening.conf` で鍵認証のみ・rootログイン禁止・`AllowUsers ubuntu deploy`
5. Docker（公式aptリポジトリ）、ログのローテーション（`/etc/docker/daemon.json`）
6. デプロイ専用ユーザー `deploy`（dockerグループ、鍵は `restrict` 付き）

## デプロイ

main にマージ → CI成功 → `Deploy` ワークフローが自動で実行される。

1. サーバー・Webのイメージをビルドし、GHCRに `<コミットSHA>` タグでpush
2. `compose.prod.yml` と `deploy.sh` をサーバーに送り、SSHで `deploy.sh` を実行
   - pull → postgres/redis起動 → `alembic upgrade head` → 全サービス起動（healthy待ち）
3. `https://…/health/ready` で、DBとRedisへの接続まで確認

手動で実行する場合：`gh workflow run Deploy`

## ロールバック

```bash
ssh territory-deploy 'IMAGE_TAG=<戻したいコミットのSHA(12桁)> bash /opt/territory-battle/deploy.sh'
```

直近1週間分のイメージはサーバーに残してある。マイグレーションを含む変更を戻す場合は、先に `alembic downgrade` が必要かどうかを確認する。

## よく使うコマンド（サーバー上）

```bash
cd /opt/territory-battle
docker compose -f compose.prod.yml ps
docker compose -f compose.prod.yml logs -f --tail=100 server
docker compose -f compose.prod.yml exec server python -m game_server.ranking.rebuild   # ランキングの再構築
docker stats --no-stream                                                                 # メモリ使用量
```

## 秘密情報の管理

- GitHub Environment `production`（mainブランチからのみ利用可）：`SSH_PRIVATE_KEY`, `SSH_KNOWN_HOSTS`（secrets）/ `SSH_HOST`, `SITE_DOMAIN`（variables）
- サーバーの `/opt/territory-battle/.env`（権限600、deployユーザー所有）：DBパスワード・JWT秘密鍵。サーバー上で生成し、外部には持ち出さない

## 管理者アカウント

管理者は、サーバーに入れる人だけがコマンドで作れる（APIからは作れない）。手元のPCから実行する。

```bash
# 作成（権限は viewer / operator / admin）
ssh -t territory 'sudo docker exec -it territory-battle-server-1 python -m game_server.admin.cli create <ユーザー名> --role admin'

# 無効化（ログイン中のセッションもすぐに切れる）
ssh -t territory 'sudo docker exec -it territory-battle-server-1 python -m game_server.admin.cli disable <ユーザー名>'
```

- 認証アプリのキーは作成時に一度だけ表示される。スクリーンショットなどで残さない。
- パスワードや認証アプリを失くしたときは、古いアカウントを無効化し、別のユーザー名で作り直す。
- `JWT_SECRET` を変えると、全管理者の2要素認証が使えなくなる。変えたあとは管理者を作り直す。
- Redisが止まっている間は、管理者はログインできない（総当たりを防げないため）。

## バックアップ

`backup.sh` を deploy ユーザーのcronで毎日4:15に実行し、`/opt/territory-battle/backups` に7日分を残す。

```bash
# 手動で実行する
ssh territory-deploy 'bash /opt/territory-battle/backup.sh'

# 復元の練習（本番ではなく、検証用のDBに戻す）
ssh territory-deploy 'cd /opt/territory-battle && docker compose -f compose.prod.yml exec -T postgres createdb -U game restore_test \
  && gunzip -c backups/<ファイル名>.sql.gz | docker compose -f compose.prod.yml exec -T postgres psql -q -U game -d restore_test \
  && docker compose -f compose.prod.yml exec -T postgres dropdb -U game restore_test'
```

今後の課題：バックアップをサーバーの外（別のストレージ）にも保存する。
