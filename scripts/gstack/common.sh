# shellcheck shell=bash
# Shared by the gstack /verify scripts: run from the repository root, with pnpm on
# PATH even where only corepack provides it (a Mac where corepack was never enabled).
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT" || exit 1
if ! command -v pnpm >/dev/null 2>&1 && command -v corepack >/dev/null 2>&1; then
  shim="$(mktemp -d "${TMPDIR:-/tmp}/uw-pnpm.XXXXXX")"
  printf '#!/bin/sh\nexec corepack pnpm "$@"\n' >"$shim/pnpm"
  chmod +x "$shim/pnpm"
  PATH="$shim:$PATH"
  export PATH
fi
