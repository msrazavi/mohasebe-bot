#!/usr/bin/env bash
set -Eeuo pipefail
root=${1:?deploy root required}
sha=${2:?commit SHA required}
[[ "$sha" =~ ^[a-f0-9]{40}$ ]]
release="$root/releases/$sha"
env_file="$root/.env"
test -d "$release"
test -r "$env_file"
exec 9>"$root/deploy.lock"
flock -n 9
compose() { docker compose --project-name mohasebe --env-file "$env_file" -f "$1/compose.yaml" "${@:2}"; }
old=$(readlink -f "$root/current" || true)
if [[ -n "$old" && ! -d "$old" ]]; then old=; fi
export BOT_IMAGE="mohasebe-bot:$sha"
if [[ "$old" == "$release" ]]; then
  compose "$release" up -d --no-recreate --wait --wait-timeout 100 db
  compose "$release" up -d --no-deps --no-build --wait --wait-timeout 150 bot
  exit
fi
docker build --tag "$BOT_IMAGE" "$release"
compose "$release" up -d --no-recreate --wait --wait-timeout 100 db
if [[ "$(compose "$release" exec -T db psql -U postgres -d mohasebe -tAc \
  "SELECT to_regclass('public.schema_versions') IS NOT NULL" | tr -d '[:space:]')" == "f" ]]; then
  echo 'fresh database: no application data yet, skipping the pre-release backup' >&2
else
  bash "$release/deploy/scripts/backup.sh" "$release" "$env_file" deploy
fi
rollback() {
  if [[ -n "$old" && "$old" != "$release" ]]; then
    export BOT_IMAGE="mohasebe-bot:${old##*/}"
    compose "$old" up -d --no-deps --no-build --wait --wait-timeout 150 bot
  else
    compose "$release" stop bot
  fi
}
compose "$release" stop bot
if ! compose "$release" run --rm --no-deps bot migrate ||
   ! compose "$release" run --rm --no-deps bot doctor ||
   ! compose "$release" up -d --no-deps --no-build --wait --wait-timeout 150 bot; then
  rollback
  echo 'release did not pass migration/doctor/readiness' >&2
  exit 1
fi
pointer="$root/.current.$sha.$$"
ln -s "$release" "$pointer"
mv -Tf "$pointer" "$root/current"
