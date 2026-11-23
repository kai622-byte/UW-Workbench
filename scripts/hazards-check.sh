#!/usr/bin/env bash
# make hazards-check: ask each public hazard service once about a public landmark and
# print what came back (depth contract section 16, H14). For a person to run when a
# service changes; not run by `make check` or CI. Sends only the landmark's address and
# its coordinates, with a fixed client name and no contact detail.
#
#   bash scripts/hazards-check.sh                                  # the White House
#   bash scripts/hazards-check.sh "200 E Colfax Ave, Denver, CO 80203"
#   RECORD=api/tests/fixtures/public_hazards/<name> bash scripts/hazards-check.sh "<address>"
#
# RECORD saves each raw answer as a test fixture. Use a public landmark's address only,
# never an address from a submission.
set -euo pipefail
cd "$(dirname "$0")/../api"
args=()
if [[ $# -gt 0 ]]; then
  args+=(--address "$1")
fi
if [[ -n "${RECORD:-}" ]]; then
  case "$RECORD" in
    /*) args+=(--record "$RECORD") ;;
    *) args+=(--record "../${RECORD}") ;;
  esac
fi
exec uv run python -m app.outside.public_hazards "${args[@]+"${args[@]}"}"
