# Shared by the Conductor setup, run and archive scripts, and by up.sh and down.sh
# for agents (sourced, not run).
#
# Each Conductor workspace gets its own pair of databases on one PostgreSQL server
# shared by every workspace on the machine, its own ports (ten, see below)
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

# shellcheck shell=bash disable=SC2034  # sourced: its variables are for the scripts that load it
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

# Database names come from the workspace name and a checksum of its folder, so two
# workspaces never share one, even if their names differ only in punctuation
# (sun-valley -> uw_sun_valley_<checksum>_dev and uw_sun_valley_<checksum>_test).
WORKSPACE="${CONDUCTOR_WORKSPACE_NAME:-$(basename "$ROOT")}"
SLUG="$(printf '%s' "$WORKSPACE" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9\n' '_' | cut -c1-30)"
CHECKSUM="$(printf '%s' "$ROOT" | cksum | cut -d' ' -f1)"
DB_DEV="uw_${SLUG}_${CHECKSUM}_dev"
DB_TEST="uw_${SLUG}_${CHECKSUM}_test"

# Ten ports per workspace: the web app on the first, the API on the second. The rest
# are spare. Conductor gives them in CONDUCTOR_PORT. Elsewhere (Orca, a plain
# checkout) the block comes from the folder's checksum, between 20000 and 29999:
# below Conductor's 55000 and macOS's ephemeral ports, the same on every run, and
# two workspaces share one only by a 1-in-1000 chance.
CALLER_WEB_PORT="${WEB_PORT:-}"
CALLER_API_PORT="${API_PORT:-}"
if [ -n "${CONDUCTOR_PORT:-}" ]; then
  WEB_PORT="$CONDUCTOR_PORT"
else
  WEB_PORT="$((20000 + CHECKSUM % 1000 * 10))"
fi
API_PORT="$((WEB_PORT + 1))"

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
    # Two workspaces set up at once must not both start (or create) the server. mkdir
    # is atomic, and macOS has no flock.
    local lock="${TMPDIR:-/tmp}/uw-workbench-pg-$PG_PORT.lock" waited=0
    until mkdir "$lock" 2>/dev/null; do
      sleep 1
      waited=$((waited + 1))
      if [ "$waited" -ge 120 ]; then fail "another setup has held $lock for 2 minutes." \
        "If no setup is running, remove it: rmdir $lock"; fi
    done
    trap 'rmdir "$lock" 2>/dev/null || true' EXIT
    if ! pg_running; then
      say "Starting the shared PostgreSQL server ($PG_DATA, port $PG_PORT)"
      PG_BIN="$(dirname "$(command -v pg_ctl)")" PGDATA_DIR="$PG_DATA" PGPORT="$PG_PORT" \
        "$ROOT/scripts/local-postgres.sh" start >/dev/null
    fi
    rmdir "$lock" 2>/dev/null || true
    trap - EXIT
  fi
  pg_running || fail "PostgreSQL did not start on port $PG_PORT." "See $PG_DATA/server.log."
  local version
  version="$(psql -X -At -d postgres -c 'SHOW server_version_num')"
  [ "$version" -ge 160000 ] || fail "the PostgreSQL server on port $PG_PORT is older than 16 ($version)."
}

psql_admin() { psql -X -q -v ON_ERROR_STOP=1 -d postgres "$@"; }

# -- for up.sh and down.sh ---------------------------------------------------------

# An agent's shell may not have CONDUCTOR_PORT, so the ports above can be wrong there.
# Picks them as the Makefile does: from the caller's environment, else .env (written by
# setup.sh), else the ones above. Exported, so make uses the same.
use_workspace_ports() {
  local from_env
  from_env="$(sed -n 's/^WEB_PORT=//p' "$ROOT/.env" 2>/dev/null | tail -1)"
  WEB_PORT="${CALLER_WEB_PORT:-${from_env:-$WEB_PORT}}"
  from_env="$(sed -n 's/^API_PORT=//p' "$ROOT/.env" 2>/dev/null | tail -1)"
  API_PORT="${CALLER_API_PORT:-${from_env:-$API_PORT}}"
  export WEB_PORT API_PORT
}

# Process IDs listening on a TCP port, one per line (none if the port is free).
listeners() { lsof -nP -t -iTCP:"$1" -sTCP:LISTEN 2>/dev/null || true; }

# What is listening on a port, for a message.
describe_port() { lsof -nP -iTCP:"$1" -sTCP:LISTEN 2>/dev/null || echo "(nothing)"; }

# Whether a process belongs to this workspace: its working folder or its command line
# is under $ROOT. Another workspace's stack never passes.
owned_by_workspace() {
  local pid="$1" cwd cmd
  cwd="$(lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p' | head -1)"
  case "$cwd/" in "$ROOT"/*) return 0 ;; esac
  cmd="$(ps -o command= -p "$pid" 2>/dev/null || true)"
  case " $cmd " in *" $ROOT/"* | *" $ROOT "*) return 0 ;; esac
  return 1
}
