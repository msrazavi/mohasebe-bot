#!/usr/bin/env bash
set -Eeuo pipefail
root=${1:?deploy root required}
sha=${2:?previous SHA required}
[[ "$sha" =~ ^[a-f0-9]{40}$ ]]
exec 9>"$root/deploy.lock"
flock -n 9
release="$root/releases/$sha"
test -r "$release/compose.yaml"
export BOT_IMAGE="mohasebe-bot:$sha"
docker image inspect "$BOT_IMAGE" >/dev/null
docker compose --project-name mohasebe --env-file "$root/.env" -f "$release/compose.yaml" \
  up -d --no-deps --no-build --wait --wait-timeout 150 bot
pointer="$root/.current.$sha.$$"
ln -s "$release" "$pointer"
mv -Tf "$pointer" "$root/current"
