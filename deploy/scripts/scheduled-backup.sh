#!/usr/bin/env bash
set -Eeuo pipefail
root=${1:?deploy root required}
tier=${2:?daily or weekly required}
case "$tier" in daily|weekly) ;; *) exit 2 ;; esac
exec 9>"$root/deploy.lock"
flock -w 900 9
release=$(readlink -f "$root/current")
bash "$release/deploy/scripts/backup.sh" "$release" "$root/.env" "$tier"
