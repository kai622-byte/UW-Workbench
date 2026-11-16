#!/usr/bin/env bash
# Conductor's Run button: the API and the web app on this workspace's own ports, with
# the shared PostgreSQL server started if it is not running. Ctrl-C stops both.
source "$(dirname "$0")/common.sh"
cd "$ROOT"
ensure_postgres
# Both stay in this script's process group; stopping the script stops both.
trap 'trap - EXIT INT TERM; kill 0 2>/dev/null || true' EXIT INT TERM
make api &
api=$!
make web &
web=$!
# macOS has bash 3.2, without wait -n: stop when either one stops.
while kill -0 "$api" 2>/dev/null && kill -0 "$web" 2>/dev/null; do sleep 1; done
