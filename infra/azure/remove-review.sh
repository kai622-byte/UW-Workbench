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

remove_one() {
  local link="$1" app="uw-workbench-$1" fqdn
  fqdn=$(az containerapp show -n "$app" -g "$RG" --query properties.configuration.ingress.fqdn \
    -o tsv --only-show-errors 2>/dev/null || true)
  az containerapp delete -n "$app" -g "$RG" --yes --only-show-errors 2>/dev/null || true
  az rest --method delete --only-show-errors \
    --uri "https://management.azure.com/subscriptions/$SUBSCRIPTION_ID/resourceGroups/$RG/providers/Microsoft.App/jobs/$app-mailbox?api-version=2024-03-01" \
    >/dev/null 2>&1 || true
  az postgres flexible-server db delete -g "$RG" --server-name "$AZURE_POSTGRES_SERVER" \
    --name "uw_workbench_${link//-/_}" --yes --only-show-errors 2>/dev/null || true
  az storage container delete --account-name "$AZURE_STORAGE_ACCOUNT" --auth-mode login \
    --name "documents-$link" --only-show-errors >/dev/null 2>&1 || true
  # Its sign-in return address on the gate (a twin has none).
  if [ -n "$fqdn" ] && [ -n "${GATE_CLIENT_ID:-}" ]; then
    local callback="https://$fqdn/.auth/login/aad/callback" uris
    uris=$(az ad app show --id "$GATE_CLIENT_ID" --query web.redirectUris -o json 2>/dev/null || echo "[]")
    if jq -e --arg c "$callback" 'index($c)' <<<"$uris" >/dev/null; then
      # shellcheck disable=SC2046
      az ad app update --id "$GATE_CLIENT_ID" \
        --web-redirect-uris $(jq -r --arg c "$callback" 'map(select(. != $c)) | .[]' <<<"$uris")
    fi
  fi
  echo "Removed $app, its database, document folder and any mailbox job."
}

remove_one "$LINK"
if [[ "$LINK" != *-verify ]]; then remove_one "$LINK-verify"; fi
