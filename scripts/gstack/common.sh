# shellcheck shell=bash
# Shared by the gstack /verify and /health scripts: run from the repository root, with
# pnpm on PATH even where only corepack provides it (a Mac where corepack was never enabled).
# The stand-in pnpm is written once to .local/pnpm-shim in the workspace and reused.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT" || exit 1
if ! command -v pnpm >/dev/null 2>&1 && command -v corepack >/dev/null 2>&1; then
  shim="$ROOT/.local/pnpm-shim"
  # Written beside its final name and renamed, so two runs at once never see half a file.
  # A failure only warns: a script that does not need pnpm still runs.
  if [ ! -x "$shim/pnpm" ] && ! {
    mkdir -p "$shim" &&
      printf '#!/bin/sh\nexec corepack pnpm "$@"\n' >"$shim/pnpm.$$" &&
      chmod +x "$shim/pnpm.$$" &&
      mv -f "$shim/pnpm.$$" "$shim/pnpm"
  }; then
    rm -f "$shim/pnpm.$$" 2>/dev/null || true
    echo "common.sh: could not write the pnpm shim in $shim" >&2
  fi
  if [ -x "$shim/pnpm" ]; then
    PATH="$shim:$PATH"
    export PATH
  fi
fi
