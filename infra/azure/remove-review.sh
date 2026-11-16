#!/usr/bin/env bash
# Removes one review link: its app, database, document folder and mailbox job, and its
# sign-in return address on the gate. For a lane, its test twin goes too.
#
#   infra/azure/remove-review.sh m2a-verify   # the throwaway twin the browser tests used
#   infra/azure/remove-review.sh m2a          # a lane's link, when its branch is deleted
#
# The standing main link is never removed by this script.
set -euo pipefail
LINK="${1:?usage: remove-review.sh <lane code, e.g. m2a, or m2a-verify>}"
: "${AZURE_RESOURCE_GROUP:?}" "${AZURE_POSTGRES_SERVER:?}" "${AZURE_STORAGE_ACCOUNT:?}"
if ! [[ "$LINK" =~ ^(m[0-9]+[a-z]?|main-verify|m[0-9]+[a-z]?-verify)$ ]]; then
  echo "Only a lane's link (m2a) or a test twin (m2a-verify, main-verify) is removed, not '$LINK'." >&2
  exit 1
fi
RG="$AZURE_RESOURCE_GROUP"
SUBSCRIPTION_ID=$(az account show --query id -o tsv)

exists() { "$@" >/dev/null 2>&1; }

remove_one() {
  local app="uw-workbench-$1" db="uw_workbench_${1//-/_}" folder="documents-$1" fqdn
  local job_uri="https://management.azure.com/subscriptions/$SUBSCRIPTION_ID/resourceGroups/$RG/providers/Microsoft.App/jobs/$app-mailbox?api-version=2024-03-01"
  fqdn=$(az containerapp show -n "$app" -g "$RG" --query properties.configuration.ingress.fqdn \
    -o tsv --only-show-errors 2>/dev/null || true)
  # Each delete may find nothing to delete; what counts is that nothing is left after.
  az containerapp delete -n "$app" -g "$RG" --yes --only-show-errors 2>/dev/null || true
  az rest --method delete --uri "$job_uri" --only-show-errors >/dev/null 2>&1 || true
  az postgres flexible-server db delete -g "$RG" --server-name "$AZURE_POSTGRES_SERVER" \
    --name "$db" --yes --only-show-errors 2>/dev/null || true
  az storage container delete --account-name "$AZURE_STORAGE_ACCOUNT" --auth-mode login \
    --name "$folder" --only-show-errors >/dev/null 2>&1 || true
  # Its sign-in return address on the gate (a twin has none).
  if [ -n "$fqdn" ] && [ -n "${GATE_CLIENT_ID:-}" ]; then
    local callback="https://$fqdn/.auth/login/aad/callback" object uris
    object=$(az ad app show --id "$GATE_CLIENT_ID" --query id -o tsv)
    uris=$(az ad app show --id "$GATE_CLIENT_ID" --query web.redirectUris -o json)
    if jq -e --arg c "$callback" 'index($c)' <<<"$uris" >/dev/null; then
      az rest --method patch --uri "https://graph.microsoft.com/v1.0/applications/$object" \
        --headers "Content-Type=application/json" --only-show-errors \
        --body "$(jq -c --arg c "$callback" '{web: {redirectUris: map(select(. != $c))}}' <<<"$uris")"
    fi
  fi

  local left=()
  if exists az containerapp show -n "$app" -g "$RG"; then left+=("app $app"); fi
  if exists az rest --method get --uri "$job_uri"; then left+=("mailbox job $app-mailbox"); fi
  if exists az postgres flexible-server db show -g "$RG" --server-name "$AZURE_POSTGRES_SERVER" --name "$db"; then
    left+=("database $db")
  fi
  if [ "$(az storage container exists --account-name "$AZURE_STORAGE_ACCOUNT" --auth-mode login \
    --name "$folder" --query exists -o tsv 2>/dev/null)" != "false" ]; then
    left+=("document folder $folder")
  fi
  if [ "${#left[@]}" -gt 0 ]; then
    echo "Could not remove: ${left[*]}. Run this again." >&2
    return 1
  fi
  echo "Removed $app, its database, document folder and any mailbox job."
}

remove_one "$LINK"
if [[ "$LINK" != *-verify ]]; then remove_one "$LINK-verify"; fi
