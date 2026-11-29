#!/usr/bin/env bash
# 本番DBのバックアップ（deployユーザーのcronで毎日実行し、7日分を残す）
set -euo pipefail
cd "$(dirname "$0")"

umask 077
mkdir -p backups
file="backups/territory-$(date +%Y%m%d-%H%M%S).sql.gz"

docker compose -f compose.prod.yml exec -T postgres \
  sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner' | gzip > "$file"

find backups -name 'territory-*.sql.gz' -mtime +7 -delete
echo "$(date '+%F %T') backup: $file ($(du -h "$file" | cut -f1))"
