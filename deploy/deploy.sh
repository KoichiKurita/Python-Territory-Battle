#!/usr/bin/env bash
# 本番サーバーで実行するデプロイスクリプト.
# GitHub Actions から SSH 経由で呼ばれる。手動でのロールバックにも使う:
#   IMAGE_TAG=<戻したいコミットのSHA> bash /opt/territory-battle/deploy.sh
set -euo pipefail

: "${IMAGE_TAG:?IMAGE_TAG を指定してください}"
export IMAGE_TAG
cd "$(dirname "$0")"

compose() { docker compose -f compose.prod.yml "$@"; }

# GHCR へのログインは、このデプロイの間だけ（トークンは標準入力で受け取る）
if [[ -n "${GHCR_USER:-}" ]]; then
  docker login ghcr.io -u "$GHCR_USER" --password-stdin
  trap 'docker logout ghcr.io >/dev/null 2>&1 || true' EXIT
fi

compose pull
compose up -d --wait postgres redis
compose run --rm -T server alembic upgrade head
compose up -d --wait --remove-orphans
compose ps

# 手動で compose を操作するときのために、稼働中のタグを .env に記録する
sed -i '/^IMAGE_TAG=/d' .env
echo "IMAGE_TAG=${IMAGE_TAG}" >> .env

# 1週間より古い未使用のイメージを削除する（直近のものはロールバック用に残す）
docker image prune -af --filter "until=168h" >/dev/null
echo "deployed: ${IMAGE_TAG}"
