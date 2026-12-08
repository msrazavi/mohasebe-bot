#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
release=${1:?release directory required}
env_file=${2:?absolute env file required}
tier=${3:-daily}
case "$tier" in daily|weekly|deploy) ;; *) exit 2 ;; esac
value() { sed -n "s/^$1=//p" "$env_file" | tail -n1; }
recipient=$(value BACKUP_AGE_RECIPIENT)
directory=$(value BACKUP_DIR)
remote=$(value BACKUP_REMOTE)
test -n "$recipient" || { echo 'BACKUP_AGE_RECIPIENT is required' >&2; exit 2; }
test -n "$directory" || { echo 'BACKUP_DIR is required' >&2; exit 2; }
root="${directory%/}/$tier"
install -d -m 0700 "$root"
name="mohasebe-$(date -u +%Y%m%dT%H%M%S)-$$.dump.age"
part=$(mktemp "$root/.backup.XXXXXX")
trap 'rm -f -- "$part"' EXIT
docker compose --project-name mohasebe --env-file "$env_file" -f "$release/compose.yaml" \
  exec -T db pg_dump -Fc -U postgres mohasebe | age -r "$recipient" -o "$part"
test -s "$part"
mv -T "$part" "$root/$name"
if [[ -n "$remote" ]]; then
  rclone copyto "$root/$name" "${remote%/}/$tier/$name" --retries 3
else
  echo 'encrypted backup kept locally; offsite destination not configured' >&2
fi
touch "$root/.last-success"
keep_key=BACKUP_DAILY_KEEP
[[ "$tier" != weekly ]] || keep_key=BACKUP_WEEKLY_KEEP
keep=$(value "$keep_key")
if [[ ! "$keep" =~ ^[1-9][0-9]{0,2}$ ]]; then
  keep=14
  [[ "$tier" != weekly ]] || keep=8
fi
find "$root" -maxdepth 1 -type f -name 'mohasebe-*.dump.age' -printf '%f\n' |
  sort -r | tail -n "+$((keep+1))" |
  while IFS= read -r old; do rm -f -- "$root/$old"; done
printf '%s\n' "$root/$name"
