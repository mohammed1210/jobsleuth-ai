#!/usr/bin/env bash
# Test accounting only against a disposable PostgreSQL server.
set -euo pipefail
cd "$(dirname "$0")/../.."
db="$(docker run --rm -d -e POSTGRES_HOST_AUTH_METHOD=trust postgres:16)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"; docker stop "$db" >/dev/null 2>&1 || true' EXIT
for _ in $(seq 1 30); do
    if docker exec "$db" pg_isready -U postgres >/dev/null 2>&1; then break; fi
    sleep 1
done
sql() { docker exec -i "$db" psql -X -qAt -v ON_ERROR_STOP=1 -U postgres "$@"; }
sql <<'SQL'
create role anon;
create role authenticated;
create role service_role bypassrls;
create schema auth;
create table auth.users (id uuid primary key);
insert into auth.users values ('00000000-0000-4000-8000-000000000001');
SQL
sql < ops/billing/paid_action_usage.sql
reservation="select public.billing_reserve_paid_usage('00000000-0000-4000-8000-000000000001','paid_application_support',3);"
pids=()
for i in $(seq 1 10); do
    sql -c "set role service_role; $reservation" > "$tmp/$i" &
    pids+=("$!")
done
for pid in "${pids[@]}"; do wait "$pid"; done
test "$(cat "$tmp"/* | sort | tr -d '\n')" = 'fffffffttt'
test "$(sql -c 'select used from public.billing_paid_usage;')" = 3
sql -c 'update public.billing_paid_usage set utc_day = utc_day - 1;'
test "$(sql -c "set role service_role; $reservation")" = t
for role in anon authenticated; do
    if sql -c "set role $role; $reservation" >/dev/null 2>&1; then
        echo "Unexpected paid usage RPC access for $role" >&2
        exit 1
    fi
done
echo 'Paid usage concurrency, exhaustion, UTC buckets and RPC role checks passed'
