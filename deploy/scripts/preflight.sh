#!/usr/bin/env bash
# Read-only readiness check for the shared VPS. It never prints secret values.
set -Eeuo pipefail
root=${1:-/opt/raaheroshan/mohasebe-bot}
env_file="$root/.env"
failures=0
ok() { printf 'OK   %s\n' "$1"; }
bad() { printf 'FAIL %s\n' "$1"; failures=$((failures + 1)); }
warn() { printf 'WARN %s\n' "$1"; }
value() { sed -n "s/^$1=//p" "$env_file" 2>/dev/null | tail -n1 || true; }

if [[ -r "$env_file" ]]; then
  ok "env file readable: $env_file"
else
  bad "env file missing or unreadable: $env_file"
fi
mode=$(stat -c %a "$env_file" 2>/dev/null || echo unknown)
if [[ "$mode" == 600 ]]; then
  ok ".env mode 600"
else
  bad ".env mode is $mode; run: chmod 600 $env_file"
fi

postgres_password=$(value POSTGRES_PASSWORD)
app_password=$(value APP_DB_PASSWORD)
database_url=$(value DATABASE_URL)
token=$(value BALE_TOKEN)
update_mode=$(value UPDATE_MODE)

check_required() {
  if [[ -n "$2" ]]; then ok "$1 is set"; else bad "$1 is empty"; fi
}
check_required POSTGRES_PASSWORD "$postgres_password"
check_required APP_DB_PASSWORD "$app_password"
check_required DATABASE_URL "$database_url"
check_required BALE_TOKEN "$token"
if [[ -n "$postgres_password" && "$postgres_password" == "$app_password" ]]; then
  bad "POSTGRES_PASSWORD and APP_DB_PASSWORD must differ"
fi

if [[ "$database_url" =~ ^postgres(ql)?://mohasebe:([^@]*)@db:5432/mohasebe$ ]]; then
  ok "DATABASE_URL targets db:5432/mohasebe"
  if [[ "${BASH_REMATCH[2]}" == "$app_password" ]]; then
    ok "DATABASE_URL password matches APP_DB_PASSWORD"
  else
    bad "DATABASE_URL password differs from APP_DB_PASSWORD; use hex passwords or URL-encode the password"
  fi
else
  bad "DATABASE_URL must be postgresql://mohasebe:PASSWORD@db:5432/mohasebe"
fi

if [[ "$token" =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]]; then
  ok "BALE_TOKEN shape looks valid (acceptance is checked by the bot doctor command)"
else
  bad "BALE_TOKEN is missing or malformed"
fi
if [[ "$update_mode" == polling ]]; then
  ok "UPDATE_MODE=polling"
else
  bad "UPDATE_MODE must be polling, found '${update_mode:-empty}'"
fi

for tool in docker flock age; do
  if command -v "$tool" >/dev/null 2>&1; then
    ok "$tool is installed"
  else
    bad "$tool is missing"
  fi
done
if docker compose version >/dev/null 2>&1; then
  ok "docker compose plugin available"
else
  bad "docker compose plugin is missing"
fi
if docker info >/dev/null 2>&1; then
  ok "docker daemon reachable for $(id -un)"
else
  bad "docker daemon not reachable; the deploy user needs docker access"
fi

recipient=$(value BACKUP_AGE_RECIPIENT)
directory=$(value BACKUP_DIR)
if [[ "$recipient" =~ ^age1[0-9a-z]+$ ]]; then
  ok "BACKUP_AGE_RECIPIENT is set"
else
  warn "BACKUP_AGE_RECIPIENT is empty: the first release works, every later release needs it"
fi
if [[ "$directory" == /* ]]; then
  ok "BACKUP_DIR=$directory"
else
  warn "BACKUP_DIR must be an absolute path before the second release"
fi

if [[ -w "$root" ]]; then
  ok "$root is writable by $(id -un)"
else
  bad "$root is not writable by $(id -un)"
fi
if [[ -d "$root/releases" && -w "$root/releases" ]]; then
  ok "$root/releases is writable"
else
  warn "$root/releases does not exist yet; the deploy workflow creates it"
fi

http_code() { curl -sS -o /dev/null --max-time 20 -w '%{http_code}' "$1" 2>/dev/null || echo 000; }
code=$(http_code https://tapi.bale.ai/)
if [[ "$code" != 000 ]]; then
  ok "tapi.bale.ai reachable (HTTP $code)"
else
  bad "tapi.bale.ai unreachable from this host; polling cannot work"
fi
code=$(http_code https://pypi.org/simple/psycopg/)
if [[ "$code" == 200 ]]; then
  ok "PyPI reachable (needed by docker build)"
else
  bad "PyPI not reachable from this host (HTTP $code); docker build will fail"
fi
code=$(http_code https://docker-mirror.liara.ir/v2/)
if [[ "$code" == 200 || "$code" == 401 ]]; then
  ok "docker-mirror.liara.ir reachable (HTTP $code)"
else
  bad "docker-mirror.liara.ir not reachable (HTTP $code); image pulls will fail"
fi

printf 'RESULT: %s\n' "$([[ "$failures" -eq 0 ]] && echo ok || echo "$failures check(s) failed")"
[[ "$failures" -eq 0 ]]
