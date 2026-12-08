#!/usr/bin/env bash
set -Eeuo pipefail
dump=${1:?encrypted backup required}
key=${2:?age identity file required}
container="mohasebe-restore-$(date +%s)-$$"
image='docker-mirror.liara.ir/library/postgres:17-alpine@sha256:cc4e2396139bef278ab10859a6c70354cdf388d845381a01ca0aadce12f104c0'
trap 'docker container rm -f "$container" >/dev/null 2>&1 || true' EXIT
docker run -d --name "$container" --network none --env POSTGRES_HOST_AUTH_METHOD=trust "$image" >/dev/null
for ((checks=0; checks<60; checks++)); do
  if docker exec "$container" pg_isready -h 127.0.0.1 -U postgres >/dev/null 2>&1; then break; fi
  sleep 1
done
docker exec "$container" pg_isready -h 127.0.0.1 -U postgres
docker exec "$container" createdb -U postgres restore_check
age -d -i "$key" "$dump" | docker exec -i "$container" pg_restore -U postgres \
  --no-owner --no-privileges --exit-on-error --dbname restore_check
docker exec "$container" psql -U postgres -d restore_check -v ON_ERROR_STOP=1 -c \
  'SELECT version FROM schema_versions ORDER BY version; SELECT count(*) FROM users; SELECT count(*) FROM occurrences;'
