#!/usr/bin/env bash
# For agents: stops the API and the web app that up.sh started, by process group, with
# everything they started. Then, if anything still listens on this workspace's two
# ports, stops it too, but only if it belongs to this workspace (its working folder or
# command line is under this folder), so another workspace's stack is never touched.
# Nothing running is not an error.
source "$(dirname "$0")/common.sh"
cd "$ROOT"
use_workspace_ports

STATE="$ROOT/.context"

# Waits up to ten seconds for a process (or, with a leading -, a process group) to end.
ended() {
  local i=0
  while kill -0 -- "$1" 2>/dev/null; do
    [ "$i" -lt 20 ] || return 1
    sleep 0.5
    i=$((i + 1))
  done
}
stop() {
  kill -TERM -- "$1" 2>/dev/null || return 0
  ended "$1" || kill -KILL -- "$1" 2>/dev/null || true
}

# The group may have ended and its number been reused: it is ours only if one of its
# processes is this workspace's.
group_owned() {
  local pid
  for pid in $(ps -A -o pid= -o pgid= | awk -v g="$1" '$2 == g { print $1 }'); do
    if owned_by_workspace "$pid"; then return 0; fi
  done
  return 1
}

stopped_any=no
for name in api web; do
  file="$STATE/$name.pgid"
  [ -f "$file" ] || continue
  pgid="$(cat "$file")"
  if kill -0 -- "-$pgid" 2>/dev/null && group_owned "$pgid"; then
    echo "Stopping the $name (process group $pgid)"
    stop "-$pgid"
    stopped_any=yes
  fi
  rm -f "$file"
done

for port in "$API_PORT" "$WEB_PORT"; do
  for pid in $(listeners "$port"); do
    # Stopping the one before may have ended this one (uvicorn's worker, say).
    kill -0 "$pid" 2>/dev/null || continue
    if owned_by_workspace "$pid"; then
      echo "Stopping process $pid on port $port"
      stop "$pid"
      stopped_any=yes
    else
      echo "Port $port is held by process $pid, which is not this workspace's; left running." >&2
    fi
  done
done

if [ "$stopped_any" = no ]; then echo "Nothing of this workspace's was running on $WEB_PORT or $API_PORT."; fi
