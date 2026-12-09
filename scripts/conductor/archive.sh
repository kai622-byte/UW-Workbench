#!/usr/bin/env bash
# Conductor runs this when a workspace is archived: drops the workspace's own
# databases (with the test run's template and its workers' copies, if a run left
# them). The shared PostgreSQL server and the other workspaces' databases stay.
source "$(dirname "$0")/common.sh"
ensure_postgres
test_copies="$(psql_admin -At -c "SELECT datname FROM pg_database WHERE starts_with(datname, '${DB_TEST}_')")"
for db in "$DB_DEV" "$DB_TEST" $test_copies; do
  psql_admin -c "DROP DATABASE IF EXISTS \"$db\" WITH (FORCE)"
  echo "Dropped $db"
done
