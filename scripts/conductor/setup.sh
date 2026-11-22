#!/usr/bin/env bash
# Conductor runs this when it creates a workspace (.conductor/settings.toml). It can be
# run again at any time; it only does what is missing.
#
# Checks for the tools, installs the dependencies, creates this workspace's own
# development and test databases, writes .env with this workspace's ports and
# databases, and seeds the development database.
source "$(dirname "$0")/common.sh"
cd "$ROOT" || exit

say "Checking the tools"
missing=()
command -v uv >/dev/null || missing+=("uv: https://docs.astral.sh/uv/ (curl -LsSf https://astral.sh/uv/install.sh | sh)")
if command -v node >/dev/null; then
  node_major="$(node -p 'process.versions.node.split(".")[0]')"
  [ "$node_major" -ge 22 ] || missing+=("Node 22 or later (found $(node --version))")
else
  missing+=("Node 22 or later: https://nodejs.org")
fi
command -v pnpm >/dev/null || missing+=("pnpm: corepack enable pnpm (or https://pnpm.io/installation)")
command -v psql >/dev/null && command -v pg_ctl >/dev/null ||
  missing+=("PostgreSQL 16 or later with PostGIS; set PG_BIN to its bin folder if it is installed somewhere unusual")
if [ "${#missing[@]}" -gt 0 ]; then fail "these tools are missing:" "${missing[@]}"; fi
echo "uv $(uv --version | cut -d' ' -f2), node $(node --version), pnpm $(pnpm --version), $(psql --version)"

ensure_postgres
postgis="$(psql_admin -Atc "SELECT default_version FROM pg_available_extensions WHERE name = 'postgis'")"
[ -n "$postgis" ] || fail "the PostgreSQL server on port $PG_PORT has no PostGIS." \
  "Install PostGIS for the server in $(dirname "$(command -v pg_ctl)")."
echo "PostgreSQL on port $PG_PORT with PostGIS $postgis"

say "Installing dependencies"
uv sync --all-packages --frozen
(cd web && pnpm install --frozen-lockfile)

say "Checking the Playwright browser"
# PLAYWRIGHT_CHROMIUM_PATH (read by web/playwright.config.ts) may name another Chromium.
browser="${PLAYWRIGHT_CHROMIUM_PATH:-$(cd web && node -e 'console.log(require("@playwright/test").chromium.executablePath())')}"
[ -x "$browser" ] || fail "the browser for the Playwright tests is not installed." \
  "Install it with:  cd web && pnpm exec playwright install chromium" "(expected at $browser)"
echo "$browser"

say "Databases $DB_DEV and $DB_TEST"
for db in "$DB_DEV" "$DB_TEST"; do
  exists="$(psql_admin -Atc "SELECT 1 FROM pg_database WHERE datname = '$db'")"
  if [ -z "$exists" ]; then
    psql_admin -c "CREATE DATABASE \"$db\" OWNER $PG_ROLE"
    echo "Created $db"
  else
    echo "$db already exists"
  fi
done

say "Writing .env (web app on port $WEB_PORT, API on $API_PORT)"
# Conductor may copy a .env from the repository's root folder (it copies .env* by
# default). Lines this script does not manage, such as ANTHROPIC_API_KEY, are kept.
MANAGED='^[[:space:]]*(export[[:space:]]+)?(DATABASE_URL|TEST_DATABASE_URL|WEB_PORT|API_PORT|AZURE_STORAGE_CONNECTION_STRING)[[:space:]]*='
kept=""
if [ -f .env ]; then
  kept="$(grep -vE "$MANAGED" .env | grep -vE '^# (This workspace|Written by)' || true)"
fi
url="postgresql+psycopg://$PG_ROLE:workbench@localhost:$PG_PORT"
{
  echo "# Written by scripts/conductor/setup.sh for workspace '$WORKSPACE'. Run it again to rewrite."
  echo "# This workspace's own databases on the shared PostgreSQL server, and its own ports."
  echo "DATABASE_URL=$url/$DB_DEV"
  echo "TEST_DATABASE_URL=$url/$DB_TEST"
  echo "WEB_PORT=$WEB_PORT"
  echo "API_PORT=$API_PORT"
  # Empty: documents are kept in .local/documents in this workspace, not in Azurite.
  echo "AZURE_STORAGE_CONNECTION_STRING="
  if [ -n "$kept" ]; then printf '%s\n' "$kept"; fi
} >.env.new
mv .env.new .env

say "Migrating and seeding $DB_DEV"
make seed

say "Ready"
echo "Run the stack with Conductor's Run button (or: make api and make web)."
echo "Web app http://localhost:$WEB_PORT, API http://localhost:$API_PORT/docs"
echo "Checks: make check"
