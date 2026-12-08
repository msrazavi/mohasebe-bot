#!/usr/bin/env bash
set -Eeuo pipefail
root=${1:?deployment root required}
release=$(readlink -f "$root/current")
export BOT_IMAGE="mohasebe-bot:${release##*/}"
docker compose --project-name mohasebe --env-file "$root/.env" -f "$release/compose.yaml" ps
docker compose --project-name mohasebe --env-file "$root/.env" -f "$release/compose.yaml" exec -T bot python -m app status
uptime
free -m
df -h "$root"
directory=$(sed -n 's/^BACKUP_DIR=//p' "$root/.env" | tail -n 1)
test -n "$directory"
test -f "$directory/daily/.last-success"
test -n "$(find "$directory/daily/.last-success" -mmin -1560 -print)"
stat -c 'Latest daily backup: %y' "$directory/daily/.last-success"
docker compose --project-name mohasebe --env-file "$root/.env" -f "$release/compose.yaml" exec -T bot python -c \
  'import urllib.request; urllib.request.urlopen("http://127.0.0.1:8080/readyz",timeout=5)'
