#!/usr/bin/env bash
# Conductor runs this when a workspace is archived: drops the workspace's own
# databases. The shared PostgreSQL server and the other workspaces' databases stay.
source "$(dirname "$0")/common.sh"
ensure_postgres
for db in "$DB_DEV" "$DB_TEST" "${DB_TEST}_seeded"; do
  psql_admin -c "DROP DATABASE IF EXISTS \"$db\" WITH (FORCE)"
  echo "Dropped $db"
done
