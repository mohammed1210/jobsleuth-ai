#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
db="$(docker run --rm -d -e POSTGRES_HOST_AUTH_METHOD=trust postgres:16)"
trap 'docker stop "$db" >/dev/null' EXIT
for attempt in $(seq 1 30); do
    if docker exec "$db" pg_isready -U postgres >/dev/null 2>&1; then break; fi
    sleep 1
done
sql() { docker exec -i "$db" psql -X -q -v ON_ERROR_STOP=1 -U postgres "$@"; }
sql <<'SQL'
create role anon;
create role authenticated;
create role service_role bypassrls;
SQL
sql < ops/vacancies/himalayas_staging.sql
sql < ops/vacancies/test_himalayas_staging.sql
echo 'Himalayas private staging, idempotency, freshness and withdrawal checks passed'
