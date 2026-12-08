#!/usr/bin/env bash
# gstack's pregate runner (.gstack/pregate.json): runs the test files gstack selected,
# each kind with its own tool. Python tests through pytest (the workspace's own test
# database, from .env), web unit tests through vitest, browser tests (web/e2e) against
# the stack running in this workspace (Conductor's Run button), at the web port in .env.
set -uo pipefail
source "$(dirname "$0")/common.sh"

py=() unit=() e2e=()
for file in "$@"; do
  case "$file" in
    *.py) py+=("$file") ;;
    web/e2e/*.spec.ts) e2e+=("${file#web/}") ;;
    web/*.test.ts | web/*.test.tsx) unit+=("${file#web/}") ;;
    web/e2e/*) ;; # helpers and fixtures: run through the specs that use them
    web/recorded-e2e/*) # needs a stack seeded --as-of 2026-11-16, which this workspace's is not
      echo "run-tests: left out $file (run it with pnpm test:recorded-summary on a stack seeded --as-of 2026-11-16)" >&2 ;;
    *) echo "run-tests: no runner for $file" >&2; exit 2 ;;
  esac
done

status=0
if ((${#py[@]})); then uv run pytest "${py[@]}" || status=1; fi
if ((${#unit[@]})); then (cd web && pnpm exec vitest run "${unit[@]}") || status=1; fi
if ((${#e2e[@]})); then
  port="$(sed -n 's/^WEB_PORT=//p' .env 2>/dev/null | tail -1)"
  base="http://localhost:${port:-5173}"
  if ! curl -sf "$base/api/health" >/dev/null; then
    echo "Connection refused: no stack answers at $base. Start it with Conductor's Run button" \
      "(scripts/conductor/run.sh) and seed it (make reseed), then run /verify again." >&2
    exit 1
  fi
  (cd web && E2E_BASE_URL="$base" pnpm exec playwright test --reporter=list "${e2e[@]}") || status=1
fi
exit "$status"
