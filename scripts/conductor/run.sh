#!/usr/bin/env bash
# Conductor's Run button: the API and the web app on this workspace's own ports, with
# the shared PostgreSQL server started if it is not running. Ctrl-C stops both.
# It runs until stopped, so an agent should not wait on it: agents start the stack
# with up.sh, which returns once both answer, and stop it with down.sh.
source "$(dirname "$0")/common.sh"
cd "$ROOT"
ensure_postgres
# Job control gives each of the two its own process group, so stopping this script
# stops them and everything they started, and nothing else.
set -m
make api &
api=$!
make web &
web=$!
stop() {
  trap - EXIT INT TERM
  kill -TERM -- "-$api" "-$web" 2>/dev/null || true
}
trap stop EXIT INT TERM
# macOS has bash 3.2, without wait -n: stop when either one stops.
while kill -0 "$api" 2>/dev/null && kill -0 "$web" 2>/dev/null; do sleep 1; done
