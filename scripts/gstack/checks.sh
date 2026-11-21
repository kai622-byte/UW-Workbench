#!/usr/bin/env bash
# The non-test checks gstack's /verify runs (CLAUDE.md, gstack:verify:): lint and
# type-check for Python and web, as `make check` runs them. The tests are run by
# scripts/gstack/run-tests.sh on the files gstack selects (.gstack/pregate.json).
set -euo pipefail
source "$(dirname "$0")/common.sh"
make lint typecheck
