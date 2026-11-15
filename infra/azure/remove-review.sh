#!/usr/bin/env bash
# Deletes one review app, its database and its document folder, e.g. the throwaway
# twin the browser tests ran against:  infra/azure/remove-review.sh m1-verify
set -euo pipefail
MILESTONE="${1:?usage: remove-review.sh <milestone, e.g. m1-verify>}"
: "${AZURE_RESOURCE_GROUP:?}" "${AZURE_POSTGRES_SERVER:?}" "${AZURE_STORAGE_ACCOUNT:?}"
if ! [[ "$MILESTONE" =~ ^m[0-9]+[a-z]?-verify$ ]]; then
  echo "Only throwaway twins (m1-verify) are removed automatically, not '$MILESTONE'." >&2
  exit 1
fi
az containerapp delete -n "uw-workbench-${MILESTONE}" -g "$AZURE_RESOURCE_GROUP" --yes \
  --only-show-errors || true
az postgres flexible-server db delete -g "$AZURE_RESOURCE_GROUP" --server-name "$AZURE_POSTGRES_SERVER" \
  --name "uw_workbench_${MILESTONE//-/_}" --yes --only-show-errors || true
az storage container delete --account-name "$AZURE_STORAGE_ACCOUNT" --auth-mode login \
  --name "documents-${MILESTONE}" --only-show-errors >/dev/null || true
