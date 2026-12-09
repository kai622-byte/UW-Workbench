#!/usr/bin/env bash
# Conductor runs this when a workspace is archived: drops the workspace's own
# databases, then the seeded template and worker copies a test run may have left
# (<test>_seeded, <test>_gw<n>). The shared PostgreSQL server and the other
# workspaces' databases stay.
source "$(dirname "$0")/common.sh"
ensure_postgres
drop() {
  psql_admin -c "DROP DATABASE IF EXISTS \"$1\" WITH (FORCE)"
  echo "Dropped $1"
}
drop "$DB_DEV"
drop "$DB_TEST"
psql_admin -At -c "SELECT datname FROM pg_database WHERE datname ~ '^${DB_TEST}_(seeded|gw[0-9]+)\$'" |
  while read -r db; do drop "$db"; done
