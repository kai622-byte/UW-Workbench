#!/usr/bin/env bash
# Removes one review link: its app, database, document folder, mailbox and tick jobs, and its
# sign-in return address on the gate. For a lane, its test twin goes too.
#
#   infra/azure/remove-review.sh m2a-verify   # the throwaway twin the browser tests used
#   infra/azure/remove-review.sh m2a          # a lane's link, when its branch is deleted
#
# The standing main link is never removed by this script. It fails unless everything
# is confirmed gone.
set -euo pipefail
LINK="${1:?usage: remove-review.sh <lane code, e.g. m2a or bgfoundry, or m2a-verify>}"
: "${AZURE_RESOURCE_GROUP:?}" "${AZURE_POSTGRES_SERVER:?}" "${AZURE_STORAGE_ACCOUNT:?}"
: "${AZURE_CONTAINERAPPS_ENV_ID:?}"
if ! [[ "$LINK" =~ ^(m[0-9]+[a-z]?|bg[a-z0-9]{1,8})(-verify)?$|^main-verify$ ]]; then
  echo "Only a lane's link (m2a, bgfoundry) or a test twin (m2a-verify, main-verify) is removed, not '$LINK'." >&2
  exit 1
fi
RG="$AZURE_RESOURCE_GROUP"
SUBSCRIPTION_ID=$(az account show --query id -o tsv)
ENV_DOMAIN=$(az containerapp env show --ids "$AZURE_CONTAINERAPPS_ENV_ID" \
  --query properties.defaultDomain -o tsv --only-show-errors)
# shellcheck source=infra/azure/review-lib.sh
source "$(dirname "$0")/review-lib.sh"
trap gate_unlock EXIT

# gone <command…>: true if the command reports that the thing does not exist, false if
# it exists; stops the script on any other answer (no permission, throttled, offline),
# rather than taking it for "gone".
gone() {
  local out
  if out=$("$@" 2>&1); then return 1; fi
  if grep -qiE "ResourceNotFound|NotFound|was not found|could not be found|does not exist|\(404\)" <<<"$out"; then
    return 0
  fi
  echo "Could not tell whether it is gone: $out" >&2
  exit 1
}

remove_one() {
  local app="uw-workbench-$1" db="uw_workbench_${1//-/_}" folder="documents-$1"
  local job_uri="https://management.azure.com/subscriptions/$SUBSCRIPTION_ID/resourceGroups/$RG/providers/Microsoft.App/jobs/$app-mailbox?api-version=2024-03-01"
  local tick_uri="https://management.azure.com/subscriptions/$SUBSCRIPTION_ID/resourceGroups/$RG/providers/Microsoft.App/jobs/$app-tick?api-version=2024-03-01"
  local fqdn
  fqdn=$(az containerapp show -n "$app" -g "$RG" --query properties.configuration.ingress.fqdn \
    -o tsv --only-show-errors 2>/dev/null || true)
  # Each delete may find nothing to delete; what counts is the check after.
  az containerapp delete -n "$app" -g "$RG" --yes --only-show-errors 2>/dev/null || true
  az rest --method delete --uri "$job_uri" --only-show-errors >/dev/null 2>&1 || true
  az rest --method delete --uri "$tick_uri" --only-show-errors >/dev/null 2>&1 || true
  az postgres flexible-server db delete -g "$RG" --server-name "$AZURE_POSTGRES_SERVER" \
    --name "$db" --yes --only-show-errors 2>/dev/null || true
  az storage container delete --account-name "$AZURE_STORAGE_ACCOUNT" --auth-mode login \
    --name "$folder" --only-show-errors >/dev/null 2>&1 || true
  # Its sign-in return address on the gate: the app's own, and the one worked out from
  # its name, so it goes even if the app was already gone or sat in an earlier
  # environment (a twin has none; removing it is then a no-op).
  if [ -n "${GATE_CLIENT_ID:-}" ]; then
    return_address remove "https://$app.$ENV_DOMAIN/.auth/login/aad/callback"
    if [ -n "$fqdn" ] && [ "$fqdn" != "$app.$ENV_DOMAIN" ]; then
      return_address remove "https://$fqdn/.auth/login/aad/callback"
    fi
  fi

  # Some deletes finish in the background; wait up to three minutes for all of them.
  local left=()
  for _ in $(seq 1 18); do
    left=()
    gone az containerapp show -n "$app" -g "$RG" --only-show-errors || left+=("app $app")
    gone az rest --method get --uri "$job_uri" --only-show-errors || left+=("mailbox job $app-mailbox")
    gone az rest --method get --uri "$tick_uri" --only-show-errors || left+=("tick job $app-tick")
    gone az postgres flexible-server db show -g "$RG" --server-name "$AZURE_POSTGRES_SERVER" \
      --name "$db" --only-show-errors || left+=("database $db")
    case "$(az storage container exists --account-name "$AZURE_STORAGE_ACCOUNT" --auth-mode login \
      --name "$folder" --query exists -o tsv --only-show-errors)" in
      false) ;;
      true) left+=("document folder $folder") ;;
      *) echo "Could not tell whether $folder is gone." >&2; exit 1 ;;
    esac
    if [ "${#left[@]}" -eq 0 ]; then
      echo "Removed $app, its database, document folder and any mailbox and tick jobs."
      return 0
    fi
    sleep 10
  done
  echo "Still there after three minutes: ${left[*]}. Run this again." >&2
  return 1
}

remove_one "$LINK"
if [[ "$LINK" != *-verify ]]; then remove_one "$LINK-verify"; fi
