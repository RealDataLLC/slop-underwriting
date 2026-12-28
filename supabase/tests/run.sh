#!/usr/bin/env bash
# Checks the storage policies on a throwaway local Postgres. Needs initdb,
# pg_ctl and psql on PATH. Never connects to Supabase.
set -euo pipefail
cd "$(dirname "$0")/.."

dir=$(mktemp -d)
trap 'pg_ctl -D "$dir/data" -m immediate stop >/dev/null 2>&1 || true; rm -rf "$dir"' EXIT
initdb -D "$dir/data" -U postgres -A trust >/dev/null
# Socket only, no TCP port.
pg_ctl -D "$dir/data" -o "-k $dir -c listen_addresses=''" -l "$dir/log" -w start >/dev/null

run() { psql -X -q -v ON_ERROR_STOP=1 -h "$dir" -U postgres "$@"; }

for db in before after; do
    createdb -h "$dir" -U postgres "$db"
done
run -d before -f tests/stub_supabase.sql
run -d before -f migrations/20260402_create_underwriting_tables.sql
echo "Before the migration (control: every caller gets in)"
run -d before -v expect_open=1 -f tests/uw_storage_access.sql

# Roles are shared by the whole cluster, so they exist already.
grep -v '^CREATE ROLE' tests/stub_supabase.sql | run -d after
run -d after -f migrations/20260402_create_underwriting_tables.sql
run -d after -f migrations/20261225_restrict_uw_storage.sql
run -d after -f migrations/20261227_add_uw_versions_debt_columns.sql
echo "After the migration"
run -d after -f tests/uw_storage_access.sql
echo "Passed"
