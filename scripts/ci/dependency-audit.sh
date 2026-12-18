#!/usr/bin/env bash
# Both registries must answer. A failed Python check must not hide an npm advisory.
set -euo pipefail
cd "$(dirname "$0")/../.."

status=0
uv audit --locked || status=1
(cd infra/databricks && uv audit --locked) || status=1
(
  cd web &&
    pnpm install --lockfile-only --frozen-lockfile --ignore-scripts &&
    pnpm audit --audit-level low
) || status=1
exit "$status"
