# Shared by deploy-review.sh, recover-review.sh and remove-review.sh (sourced, not run).
# Expects: APP, RG, APP_URI, API_VERSION, URL, AZURE_STORAGE_ACCOUNT, and for the
# gate's return addresses GATE_CLIENT_ID.
# shellcheck shell=bash

# The state of a build in progress, so a cancelled build can be put back by the next
# step of the same job (recover-review.sh).
state_file() { echo "${RUNNER_TEMP:-/tmp}/review-link-$1.state"; }

# Waits for an ingress or app change to finish.
wait_ready() {
  local state=""
  for _ in $(seq 1 60); do
    state=$(az rest --method get --uri "$APP_URI?$API_VERSION" --query properties.provisioningState -o tsv)
    case "$state" in Succeeded) return 0 ;; Failed | Canceled) return 1 ;; esac
    sleep 5
  done
  return 1
}

# Ingress changes after the app exists touch nothing else (no new version).
restrict() {
  az containerapp ingress access-restriction set -n "$APP" -g "$RG" --rule-name runner-only \
    --ip-address "$RUNNER_IP/32" --action Allow --description "Only the build checking this version" \
    --only-show-errors >/dev/null && wait_ready
}
restricted() {
  [ "$(az rest --method get --uri "$APP_URI?$API_VERSION" \
    --query "properties.configuration.ingress.ipSecurityRestrictions[?name=='runner-only'] | length(@)" -o tsv)" = "1" ]
}
lift() {
  az containerapp ingress access-restriction remove -n "$APP" -g "$RG" --rule-name runner-only \
    --only-show-errors >/dev/null && wait_ready
}
send_traffic_to() {
  az containerapp ingress traffic set -n "$APP" -g "$RG" --revision-weight "$1=100" \
    --only-show-errors >/dev/null && wait_ready && traffic_is_on "$1"
}
traffic_is_on() {
  [ "$(az rest --method get --uri "$APP_URI?$API_VERSION" \
    --query "properties.configuration.ingress.traffic[?revisionName=='$1'].weight | [0]" -o tsv)" = "100" ]
}

# refused <base URL>: a request without a gate session gets no further than the gate,
# on the web app and on the API. It waits as long as `check` does: an app seeding an empty
# database answers nothing at all, gate included, until the seed is done.
refused() {
  local path status
  for path in / /api/health /api/auth/dev-users; do
    # A gate just written takes a little while to apply.
    for _ in $(seq 1 $(( ${CHECK_TRIES:-36} / 3 ))); do
      status=$(curl -sS -m 20 -o /dev/null -w '%{http_code}' "$1$path" || true)
      case "$status" in 401 | 302) break ;; esac
      sleep 10
    done
    case "$status" in
      401 | 302) ;;
      *) echo "Without a gate session, $1$path answered HTTP $status." >&2; return 1 ;;
    esac
  done
  echo "Without a gate session, $1 is refused."
}

# Puts back a link whose build failed or was cancelled before it was confirmed: a new
# app is deleted; an updated one goes back to the version that was running, and is
# opened again only once the traffic is back on it and the gate refuses a request
# without a session. Otherwise it stays reachable only from this runner.
rollback() {
  if [ "$FIRST" = true ]; then
    echo "Deleting $APP: it did not pass its checks." >&2
    az containerapp delete -n "$APP" -g "$RG" --yes --only-show-errors || true
    if az containerapp show -n "$APP" -g "$RG" >/dev/null 2>&1; then
      restrict || true
      echo "$APP could not be deleted; it is reachable only from this build's address." >&2
      return 1
    fi
    return 0
  fi
  echo "Going back to $RUNNING." >&2
  restrict || true
  if send_traffic_to "$RUNNING"; then
    az containerapp revision deactivate -n "$APP" -g "$RG" --revision "$NEW" \
      --only-show-errors >/dev/null 2>&1 || true
    if lift && refused "$URL"; then
      echo "$RUNNING keeps running behind the gate." >&2
      return 0
    fi
  fi
  restrict || true
  if restricted; then
    echo "$APP is left reachable only from this build's address; run the build again." >&2
  else
    echo "$APP could not be put back or closed; check it in the Azure portal." >&2
  fi
  return 1
}

# The gate's list of return addresses is shared by every link, so every change to it
# holds a lock: a lease on a blob in the review storage account.
LEASE=""
gate_lock() {
  az storage container create --account-name "$AZURE_STORAGE_ACCOUNT" --auth-mode login \
    --name locks --only-show-errors >/dev/null 2>&1 || true
  az storage blob upload --account-name "$AZURE_STORAGE_ACCOUNT" --auth-mode login \
    --container-name locks --name gate-return-addresses --data "" --overwrite false \
    --only-show-errors >/dev/null 2>&1 || true
  local out
  for _ in $(seq 1 60); do
    if out=$(az storage blob lease acquire --account-name "$AZURE_STORAGE_ACCOUNT" --auth-mode login \
      --container-name locks --blob-name gate-return-addresses --lease-duration 60 -o tsv \
      --only-show-errors 2>&1); then
      LEASE="$out"
      return 0
    fi
    # Wait only while another build holds it; anything else (no permission) is an error.
    if ! grep -qiE "LeaseAlreadyPresent|already a lease present" <<<"$out"; then
      echo "Could not take the gate's lock: $out" >&2
      echo "(Whoever runs this needs Storage Blob Data Contributor on $AZURE_STORAGE_ACCOUNT.)" >&2
      return 1
    fi
    sleep 5
  done
  echo "Another build has held the gate's lock for 5 minutes." >&2
  return 1
}
gate_unlock() {
  if [ -n "$LEASE" ]; then
    az storage blob lease release --account-name "$AZURE_STORAGE_ACCOUNT" --auth-mode login \
      --container-name locks --blob-name gate-return-addresses --lease-id "$LEASE" \
      --only-show-errors >/dev/null 2>&1 || true
    LEASE=""
  fi
}

# return_address <add|remove> <callback URL>: changes the gate's list under the lock and
# reads it back.
return_address() {
  local change="$1" callback="$2" object uris filter
  # shellcheck disable=SC2016  # $c is a jq variable, not a shell one
  if [ "$change" = add ]; then filter='. + [$c] | unique'; else filter='map(select(. != $c))'; fi
  # Nothing to change (most removals of a test twin): no lock needed.
  uris=$(az ad app show --id "$GATE_CLIENT_ID" --query web.redirectUris -o json)
  if [ "$(jq -c --arg c "$callback" "$filter" <<<"$uris")" = "$(jq -c . <<<"$uris")" ]; then
    return 0
  fi
  object=$(az ad app show --id "$GATE_CLIENT_ID" --query id -o tsv)
  gate_lock || return 1
  uris=$(az ad app show --id "$GATE_CLIENT_ID" --query web.redirectUris -o json)
  if [ "$(jq -c --arg c "$callback" "$filter" <<<"$uris")" != "$(jq -c . <<<"$uris")" ]; then
    # The lease lasts 60 seconds at most; renew it just before writing, so it cannot
    # lapse between the read above and the write.
    az storage blob lease renew --account-name "$AZURE_STORAGE_ACCOUNT" --auth-mode login \
      --container-name locks --blob-name gate-return-addresses --lease-id "$LEASE" \
      --only-show-errors >/dev/null || {
      gate_unlock
      echo "Lost the gate's lock before writing; run this again." >&2
      return 1
    }
    az rest --method patch --uri "https://graph.microsoft.com/v1.0/applications/$object" \
      --headers "Content-Type=application/json" --only-show-errors \
      --body "$(jq -c --arg c "$callback" "{web: {redirectUris: ($filter)}}" <<<"$uris")" || {
      gate_unlock
      return 1
    }
  fi
  # Graph can take a moment to show its own write.
  local present
  for _ in $(seq 1 12); do
    uris=$(az ad app show --id "$GATE_CLIENT_ID" --query web.redirectUris -o json)
    present=$(jq --arg c "$callback" 'index($c) != null' <<<"$uris")
    if { [ "$change" = add ] && [ "$present" = true ]; } ||
      { [ "$change" = remove ] && [ "$present" = false ]; }; then
      gate_unlock
      return 0
    fi
    sleep 5
  done
  gate_unlock
  echo "The gate's return addresses did not show the change ($change $callback)." >&2
  return 1
}
