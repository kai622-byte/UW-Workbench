#!/usr/bin/env bash
# One dimension of gstack's /health dashboard (CLAUDE.md, Health Stack), run from the
# repository root with pnpm provided as /verify's scripts provide it.
#
#   typecheck  mypy and tsc, as `make typecheck`
#   lint       ruff, ruff format and eslint, as `make lint`
#   test       pytest and vitest, as `make test` (needs PostgreSQL: make services)
#   deadcode   knip for the web app, vulture for the Python packages
#   shell      shellcheck on every tracked script (.shellcheckrc follows `source`)
#
# knip, vulture and shellcheck are pinned development dependencies (web/package.json and
# the dev group of pyproject.toml), installed from the lockfiles by `make install`; nothing
# is fetched at run time.
set -euo pipefail
source "$(dirname "$0")/common.sh"

case "${1:-}" in
  typecheck) make typecheck ;;
  lint) make lint ;;
  test) make test ;;
  deadcode)
    status=0
    (cd web && pnpm exec knip --no-progress) || status=$?
    uv run vulture api/app synth/uw_synth evals/uw_evals --min-confidence 80 || status=$?
    exit "$status"
    ;;
  shell) git ls-files -z '*.sh' | xargs -0 uv run shellcheck ;;
  *)
    echo "usage: $0 typecheck|lint|test|deadcode|shell" >&2
    exit 2
    ;;
esac
