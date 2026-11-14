#!/usr/bin/env bash
# Run PostgreSQL directly on this machine, for environments without Docker.
# Usage: scripts/local-postgres.sh start|stop
# Needs PostgreSQL 16 with PostGIS installed (Debian/Ubuntu: postgresql-16-postgis-3).
set -euo pipefail

PG_BIN="${PG_BIN:-/usr/lib/postgresql/16/bin}"
DATA_DIR="${PGDATA_DIR:-$(cd "$(dirname "$0")/.." && pwd)/.local/pgdata}"
PORT="${PGPORT:-5432}"

# PostgreSQL refuses to run as root, so fall back to the postgres user.
as_pg() { if [ "$(id -u)" = 0 ]; then su postgres -c "$*"; else bash -c "$*"; fi; }

case "${1:-start}" in
  start)
    if [ ! -d "$DATA_DIR/base" ]; then
      mkdir -p "$DATA_DIR"
      [ "$(id -u)" = 0 ] && chown -R postgres "$(dirname "$DATA_DIR")"
      as_pg "$PG_BIN/initdb -D '$DATA_DIR' -U postgres --auth=trust >/dev/null"
    fi
    as_pg "$PG_BIN/pg_ctl -D '$DATA_DIR' -o '-p $PORT -k /tmp' -l '$DATA_DIR/server.log' -w start"
    psql -h localhost -p "$PORT" -U postgres -v ON_ERROR_STOP=1 <<'SQL'
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'workbench') THEN
    CREATE ROLE workbench LOGIN SUPERUSER PASSWORD 'workbench';
  END IF;
END $$;
SELECT 'CREATE DATABASE workbench OWNER workbench'
  WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'workbench') \gexec
SELECT 'CREATE DATABASE workbench_test OWNER workbench'
  WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'workbench_test') \gexec
SQL
    ;;
  stop)
    as_pg "$PG_BIN/pg_ctl -D '$DATA_DIR' -m fast stop"
    ;;
  *)
    echo "usage: $0 start|stop" >&2
    exit 2
    ;;
esac
