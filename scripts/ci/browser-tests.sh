#!/usr/bin/env bash
# The browser tests against this version of the app, as a pull request runs them: a database
# of its own, freshly seeded, the built web app, invented data, no model and no secret.
#
#   bash scripts/ci/browser-tests.sh        # all of them (about five minutes)
#   bash scripts/ci/browser-tests.sh 1/2    # one half, as each of the two jobs in CI
#
# BROWSER_DATABASE_URL names the PostgreSQL server and the database, which is made anew each
# time. What the app logged is in .local/browser-tests/ afterwards.
set -euo pipefail
cd "$(dirname "$0")/../.."

part="${1:-1/1}" api="${BROWSER_API_PORT:-8017}" web="${BROWSER_WEB_PORT:-5187}"
export BROWSER_DATABASE_URL="${BROWSER_DATABASE_URL:-postgresql://workbench:workbench@localhost:5432/workbench_browser}"
[[ "$BROWSER_DATABASE_URL" =~ ^postgres(ql)?://[^/?#]+/([a-z][a-z0-9_]{0,54}_browser)$ ]] || { echo "The database is dropped first. Name it as postgresql://server/name: small letters, digits and _, 63 at most, ending in _browser." >&2; exit 2; }
database="${BASH_REMATCH[2]}"
unset "${!PG@}" # what the shell says of a server would come before the address
logs="$PWD/.local/browser-tests"
rm -rf "$logs" && mkdir -p "$logs"
# Every setting at its default, so that none comes from a workspace's .env: no model key, no live
# service, no mail.
defaults="$(cd api && uv run python -c '
import json, shlex
from app.config import Settings
for name, field in Settings.model_fields.items():
    value = field.default if isinstance(field.default, str) else json.dumps(field.default)
    print(f"export {name.upper()}={shlex.quote(value)}")')"
eval "$defaults"
export DATABASE_URL="postgresql+psycopg://${BROWSER_DATABASE_URL#*://}" LOCAL_STORAGE_DIR="$logs/files" ALLOW_SET_DATE=true API_LOG="$logs/api.log"

psql -Xq "${BROWSER_DATABASE_URL%/*}/postgres" -c "drop database if exists $database with (force)" -c "create database $database"
(cd web && pnpm exec vite build --logLevel error)
(cd api && uv run python -m app.seed --ground-truth "$logs/book.json")
trap 'kill $(jobs -p) 2>/dev/null || true' EXIT
(cd api && exec uv run uvicorn app.main:app --port "$api") > "$API_LOG" 2>&1 &
(cd web && API_PROXY_TARGET="http://localhost:$api" exec pnpm exec vite preview --port "$web" --strictPort) > "$logs/web.log" 2>&1 &
curl -sf --retry 60 --retry-delay 1 --retry-all-errors "http://localhost:$web/api/health" > /dev/null || true
# On a port that was already taken another copy of the app may answer: ours has to have logged it.
grep -q '"GET /api/health HTTP/1.1" 200' "$API_LOG" || { cat "$API_LOG" "$logs/web.log" >&2; echo "The app does not answer on port $web, or port $api or $web was taken." >&2; exit 1; }

cd web
export E2E_BASE_URL="http://localhost:$web"
# The second try of playwright.config.ts decides nothing: it says whether a test is unsteady.
run() { pnpm exec playwright test --no-deps --forbid-only --fail-on-flaky-tests --reporter=list,./e2e/none-left-out.ts,./e2e/own-submission.ts "$@"; }
run --project=chromium --shard="$part"
# These move the day or the settings of the whole book: after the others, one after the other.
if [ "${part%/*}" = "${part#*/}" ]; then
  for project in follow-ups "the switch" "after the rest" "the score settings"; do run --project="$project"; done
fi
