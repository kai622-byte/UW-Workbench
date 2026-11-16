#!/usr/bin/env bash
# Puts a link back after its build was cancelled before the link was confirmed. Run by
# review-link.yml as the step after deploy-review.sh, on the same runner, only when the
# build was cancelled; reads the state deploy-review.sh saved.
#
#   infra/azure/recover-review.sh m2a
set -euo pipefail
LINK="${1:?usage: recover-review.sh <link>}"
: "${AZURE_RESOURCE_GROUP:?}" "${AZURE_CONTAINERAPPS_ENV_ID:?}" "${AZURE_STORAGE_ACCOUNT:?}"
RG="$AZURE_RESOURCE_GROUP"
APP="uw-workbench-$LINK"
SUBSCRIPTION_ID=$(az account show --query id -o tsv)
APP_URI="https://management.azure.com/subscriptions/$SUBSCRIPTION_ID/resourceGroups/$RG/providers/Microsoft.App/containerApps/$APP"
API_VERSION="api-version=2024-03-01"
ENV_DOMAIN=$(az containerapp env show --ids "$AZURE_CONTAINERAPPS_ENV_ID" --query properties.defaultDomain -o tsv --only-show-errors)
URL="https://$APP.$ENV_DOMAIN"
# shellcheck source=infra/azure/review-lib.sh
source "$(dirname "$0")/review-lib.sh"

STATE=$(state_file "$LINK")
if [ ! -f "$STATE" ]; then
  echo "The build stopped before it changed $APP; nothing to put back."
  exit 0
fi
# shellcheck source=/dev/null
source "$STATE"
if [ "$DONE" = true ] || [[ "$LINK" == *-verify ]]; then
  echo "$APP was confirmed (or is a test twin); nothing to put back."
  exit 0
fi
rollback
