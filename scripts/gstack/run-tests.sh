#!/usr/bin/env bash
# gstack's pregate runner (.gstack/pregate.json): runs the test files gstack selected,
# each kind with its own tool. Python tests through pytest (the workspace's own test
# database, from .env), web unit tests through vitest, browser tests (web/e2e) against
# the stack running in this workspace (Conductor's Run button), at the web port in .env.
#
# One spec is left out: web/recorded-e2e/summary.spec.ts replays recorded summaries and
# needs a stack seeded --as-of 2026-11-16, which a workspace's stack is not; CI runs it.
# It is named on stderr after the runs, as the last output, and when nothing else was
# selected the runner fails, since a selected test that did not run is not a pass. Any
# other file with no runner (another file in web/recorded-e2e included) stops it, exit 2.
set -uo pipefail
source "$(dirname "$0")/common.sh"

# An empty array is never expanded with "${a[@]}": under set -u, macOS's bash 3.2 calls
# that an unbound variable. Each expansion below is behind a count.
py=() unit=() e2e=() left=()
for file in "$@"; do
  case "$file" in
    *.py) py+=("$file") ;;
    web/e2e/*.spec.ts) e2e+=("${file#web/}") ;;
    web/*.test.ts | web/*.test.tsx) unit+=("${file#web/}") ;;
    web/e2e/*) ;; # helpers and fixtures: run through the specs that use them
    web/recorded-e2e/summary.spec.ts) left+=("$file") ;;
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

if ((${#left[@]})); then
  for file in "${left[@]}"; do
    echo "run-tests: left out $file: it needs a stack seeded --as-of 2026-11-16, which this" \
      "workspace's is not. Run it against such a stack with" \
      "'cd web && E2E_BASE_URL=<its web address> pnpm test:recorded-summary'; CI runs it." >&2
  done
  if ((${#py[@]} + ${#unit[@]} + ${#e2e[@]} == 0)); then
    echo "run-tests: nothing else was selected, so no test ran: not a pass." >&2
    status=1
  fi
fi
exit "$status"
