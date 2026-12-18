#!/usr/bin/env bash
# For agents: starts the API and the web app on this workspace's own ports, detached,
# and returns once both answer. down.sh stops them. Conductor's Run button (run.sh)
# runs in the foreground until stopped, so an agent must not wait on it.
#
# The ports come from the environment, else .env, as make picks them. If both already
# answer, the stack is up and this says so. Each of the two runs in its own process
# group, so it outlives this script and the shell that ran it; the group IDs are kept
# in .context/ for down.sh, and the output goes to .context/api.log and web.log.
# Settings, optional:
#   UP_TIMEOUT   seconds to wait for both to answer (default 120)
#   PREVIEW=1    build production assets and run without reload
source "$(dirname "$0")/common.sh"
cd "$ROOT"
use_workspace_ports

STATE="$ROOT/.context"
TIMEOUT="${UP_TIMEOUT:-120}"
case "$TIMEOUT" in '' | *[!0-9]*) echo "UP_TIMEOUT must be a number of seconds, not '$TIMEOUT'." >&2 && exit 1 ;; esac
WEB_URL="http://localhost:$WEB_PORT"
API_URL="http://localhost:$API_PORT"

stopped() {
  printf '\nThe stack did not start: %s\n' "$1" >&2
  shift
  for line in "$@"; do printf '  %s\n' "$line" >&2; done
  exit 1
}
answers() { [ "$(curl -s -o /dev/null -m 2 -w '%{http_code}' "$1" 2>/dev/null)" = 200 ]; }
api_up() { answers "$API_URL/api/health"; }
web_up() { answers "$WEB_URL/"; }
addresses() {
  echo "Web app: $WEB_URL"
  echo "API:     $API_URL (health $API_URL/api/health, docs $API_URL/docs)"
}

if api_up && web_up; then
  echo "The stack is already up."
  addresses
  exit 0
fi
for port in "$API_PORT" "$WEB_PORT"; do
  if [ -n "$(listeners "$port")" ]; then
    printf '\nListening on port %s:\n' "$port" >&2
    describe_port "$port" | sed 's/^/  /' >&2
    stopped "port $port is taken, but the stack does not answer on both ports." \
      "If it is this workspace's stack, stop it with: bash scripts/conductor/down.sh"
  fi
done

ensure_postgres
mkdir -p "$STATE"
# Job control gives each of the two its own process group (as in run.sh), so down.sh
# can stop each with everything it started. nohup and no terminal input keep them
# running after this script and the agent's shell end; disown keeps bash from
# reporting them when they are stopped.
suffix=""
if [ "${PREVIEW:-}" = 1 ]; then suffix="-preview"; fi
set -m
nohup make "api$suffix" </dev/null >"$STATE/api.log" 2>&1 &
echo "$!" >"$STATE/api.pgid"
disown
nohup make "web$suffix" </dev/null >"$STATE/web.log" 2>&1 &
echo "$!" >"$STATE/web.pgid"
disown
set +m

echo "Starting the API on $API_PORT and the web app on $WEB_PORT (up to ${TIMEOUT}s)"
give_up() {
  for name in api web; do
    printf '\n-- last lines of .context/%s.log\n' "$name" >&2
    tail -n 30 "$STATE/$name.log" >&2 || true
  done
  bash "$ROOT/scripts/conductor/down.sh" >&2 || true
  stopped "$1" "The logs are in $STATE."
}
deadline=$((SECONDS + TIMEOUT))
until api_up && web_up; do
  for name in api web; do
    kill -0 "$(cat "$STATE/$name.pgid")" 2>/dev/null || give_up "the $name process ended."
  done
  [ "$SECONDS" -lt "$deadline" ] || give_up "it did not answer within ${TIMEOUT}s."
  sleep 1
done
echo "The stack is up."
addresses
