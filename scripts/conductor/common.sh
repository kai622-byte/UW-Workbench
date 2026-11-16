# Shared by the Conductor setup, run and archive scripts (sourced, not run).
#
# Each Conductor workspace gets its own pair of databases on one PostgreSQL server
# shared by every workspace on the machine, its own ports (ten from CONDUCTOR_PORT)
# and its own document and mailbox folders under .local/. Nothing else is shared.
#
# Conductor runs these scripts in a non-interactive shell, so tools installed in a
# user's own folders may not be on PATH. These are added if they exist:
#   ~/.local/shims (corepack's pnpm), ~/.local/bin (uv), ~/.local/share/node/bin,
#   $PG_BIN or ~/.local/mamba/envs/pg/bin (PostgreSQL with PostGIS, no Docker),
#   Homebrew's bin folders.
# Settings, all optional:
#   PG_BIN       folder holding pg_ctl and psql
#   UW_PGDATA    data folder of the shared server (default ~/.local/uw-pgdata)
#   UW_PGPORT    its port (default 5432)

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

# Listed from most to least preferred; each goes ahead of what PATH already holds.
prefix=""
for dir in "${PG_BIN:-}" "$HOME/.local/mamba/envs/pg/bin" "$HOME/.local/shims" \
  "$HOME/.local/bin" "$HOME/.local/share/node/bin" /opt/homebrew/bin /usr/local/bin; do
  if [ -n "$dir" ] && [ -d "$dir" ]; then prefix="$prefix$dir:"; fi
done
export PATH="$prefix$PATH"

PG_PORT="${UW_PGPORT:-5432}"
PG_DATA="${UW_PGDATA:-$HOME/.local/uw-pgdata}"
PG_ROLE=workbench
export PGHOST=localhost PGPORT="$PG_PORT" PGUSER="$PG_ROLE" PGPASSWORD=workbench

# Database names come from the workspace name (sun-valley -> uw_sun_valley_dev and
# uw_sun_valley_test), or the folder's name outside Conductor.
WORKSPACE="${CONDUCTOR_WORKSPACE_NAME:-$(basename "$ROOT")}"
SLUG="$(printf '%s' "$WORKSPACE" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9\n' '_' | cut -c1-40)"
DB_DEV="uw_${SLUG}_dev"
DB_TEST="uw_${SLUG}_test"

# Ten ports per workspace: the web app on the first, the API on the second. The rest
# are spare. Outside Conductor, the usual 5173 and 8000.
if [ -n "${CONDUCTOR_PORT:-}" ]; then
  WEB_PORT="$CONDUCTOR_PORT"
  API_PORT="$((CONDUCTOR_PORT + 1))"
else
  WEB_PORT=5173
  API_PORT=8000
fi

say() { printf '\n== %s\n' "$*"; }
fail() {
  printf '\nSetup stopped: %s\n' "$1" >&2
  shift
  for line in "$@"; do printf '  %s\n' "$line" >&2; done
  exit 1
}

pg_running() { pg_isready -q -h localhost -p "$PG_PORT" >/dev/null 2>&1; }

# Starts the shared server if it is not running. scripts/local-postgres.sh creates it
# on first use, with the workbench role.
ensure_postgres() {
  command -v pg_ctl >/dev/null || fail "PostgreSQL is not installed or not on PATH." \
    "Install PostgreSQL 16 or later with PostGIS, or set PG_BIN to the folder holding pg_ctl."
  if ! pg_running; then
    say "Starting the shared PostgreSQL server ($PG_DATA, port $PG_PORT)"
    PG_BIN="$(dirname "$(command -v pg_ctl)")" PGDATA_DIR="$PG_DATA" PGPORT="$PG_PORT" \
      "$ROOT/scripts/local-postgres.sh" start >/dev/null
  fi
  pg_running || fail "PostgreSQL did not start on port $PG_PORT." "See $PG_DATA/server.log."
}

psql_admin() { psql -X -q -v ON_ERROR_STOP=1 -d postgres "$@"; }
