#!/usr/bin/env bash
# Underwriting workbench: one-time setup of review links on Azure ("Review links" in
# docs/plan.md and README.md).
#
# Run it in Azure Cloud Shell (Bash) at https://shell.azure.com, after signing in to GitHub:
#
#   gh auth login --hostname github.com --git-protocol https --web
#   gh api -H "Accept: application/vnd.github.raw" "repos/kai622-byte/UW-Workbench/contents/infra/azure/setup-review-links.sh?ref=m1-intake-extraction" | bash
#
# It creates, in one resource group:
#   - a container registry for the app's images;
#   - a Container Apps environment, where each milestone's app sleeps when unused (or,
#     if the subscription may hold only one and another project's exists, a right to
#     place apps in that one and nothing more);
#   - a PostgreSQL server, smallest size, with PostGIS switched on;
#   - a storage account for uploaded emails and documents, reached with the apps'
#     identity (shared-key access is switched off, so no storage key exists);
#   - a Key Vault holding the database password, the sign-in signing secret and,
#     if you give it, an Anthropic API key;
#   - an identity the apps use to pull their images and read and write documents;
#   - a sign-in that lets this repository's GitHub Actions deploy, with no stored
#     password, and that can change only this resource group.
# Then it saves the names as GitHub repository variables. Safe to run again: it reuses
# what already exists.
set -euo pipefail

REPO="${REPO:-kai622-byte/UW-Workbench}"
LOCATION="${LOCATION:-eastus2}"
RG="${RG:-uw-workbench-review}"
PG_ADMIN="uwwbadmin"

step() { printf '\n== %s\n' "$*"; }

# Gives an identity a role on a resource, unless it already has it. Looks the identity
# up by its ID, not through the directory, and retries: a just-created identity takes
# a minute or two to be known everywhere.
assign_role() {
  local principal="$1" type="$2" role="$3" scope="$4" existing
  for _ in $(seq 1 20); do
    existing=$(az role assignment list --scope "$scope" --role "$role" \
      --query "[?principalId=='$principal'] | length(@)" -o tsv 2>/dev/null || echo "")
    if [ "$existing" = "1" ] || [ "$existing" = "2" ]; then return 0; fi
    if az role assignment create --assignee-object-id "$principal" --assignee-principal-type "$type" \
      --role "$role" --scope "$scope" --only-show-errors >/dev/null 2>&1; then
      return 0
    fi
    sleep 15
  done
  az role assignment create --assignee-object-id "$principal" --assignee-principal-type "$type" \
    --role "$role" --scope "$scope" --only-show-errors >/dev/null
}

# Role assignments take a minute or two to apply; retry a command until they have.
retry() {
  for _ in $(seq 1 20); do
    if "$@" >/dev/null 2>&1; then return 0; fi
    sleep 15
  done
  "$@"
}

# Saves a generated secret in Key Vault once; later runs keep the saved one.
ensure_generated_secret() {
  local name="$1" value
  if ! az keyvault secret show --vault-name "$KV" -n "$name" >/dev/null 2>&1; then
    value="$(openssl rand -hex 32)"
    retry az keyvault secret set --vault-name "$KV" -n "$name" --value "$value"
  fi
}

step "Checking you're signed in to Azure and to GitHub"
az account show --query "name" -o tsv
if ! gh auth status >/dev/null 2>&1; then
  echo "Sign in to GitHub first:  gh auth login --hostname github.com --git-protocol https --web"
  exit 1
fi
SUBSCRIPTION_ID=$(az account show --query id -o tsv)
TENANT_ID=$(az account show --query tenantId -o tsv)

step "Switching on the Azure services this uses (the first time takes a few minutes)"
for ns in Microsoft.App Microsoft.ContainerRegistry Microsoft.DBforPostgreSQL Microsoft.KeyVault \
  Microsoft.ManagedIdentity Microsoft.OperationalInsights Microsoft.Storage; do
  az provider register --namespace "$ns" --wait --only-show-errors >/dev/null
done
az extension add --name containerapp --upgrade --only-show-errors >/dev/null

step "Resource group $RG"
if ! az group show -n "$RG" >/dev/null 2>&1; then
  az group create -n "$RG" -l "$LOCATION" --tags "suffix=$(openssl rand -hex 3)" >/dev/null
fi
RG_ID=$(az group show -n "$RG" --query id -o tsv)
SUFFIX=$(az group show -n "$RG" --query tags.suffix -o tsv)
LOCATION=$(az group show -n "$RG" --query location -o tsv)
ACR="uwwbreview${SUFFIX}"
STORAGE="uwwbreview${SUFFIX}"
ENV_NAME="uw-workbench-review"
# Server names are worldwide, and a failed attempt can hold one for a while, so
# the name in use is remembered on the resource group (see the PostgreSQL step).
PG=$(az group show -n "$RG" --query tags.pgname -o tsv)
PG="${PG:-uw-workbench-review-${SUFFIX}}"
KV="uwwb-review-${SUFFIX}"
IDENTITY="uw-workbench-review-apps"
GH_APP="uw-workbench-review-github-actions"

step "Key Vault $KV (holds the secrets)"
if ! az keyvault show -n "$KV" >/dev/null 2>&1; then
  az keyvault create -n "$KV" -g "$RG" -l "$LOCATION" --enable-rbac-authorization true \
    --only-show-errors >/dev/null
fi
KV_ID=$(az keyvault show -n "$KV" --query id -o tsv)
ME=$(az ad signed-in-user show --query id -o tsv)
assign_role "$ME" User "Key Vault Secrets Officer" "$KV_ID"
# Signs the review links' sign-in tokens, so they are not the development default.
ensure_generated_secret session-secret

step "PostgreSQL server $PG (smallest size; this step takes 5-10 minutes)"
if az keyvault secret show --vault-name "$KV" -n postgres-admin-password >/dev/null 2>&1; then
  PG_PASSWORD=$(az keyvault secret show --vault-name "$KV" -n postgres-admin-password --query value -o tsv)
else
  # Upper case, lower case and digits, as Azure requires; never printed.
  PG_PASSWORD="Uwwb$(openssl rand -hex 20)"
  retry az keyvault secret set --vault-name "$KV" -n postgres-admin-password --value "$PG_PASSWORD"
  if az postgres flexible-server show -n "$PG" -g "$RG" >/dev/null 2>&1; then
    az postgres flexible-server update -n "$PG" -g "$RG" --admin-password "$PG_PASSWORD" \
      --only-show-errors >/dev/null
  fi
fi
# Prints only Azure's error text (its normal output is discarded), so the caller can
# read why an attempt failed.
create_server() {
  {
    az postgres flexible-server create -n "$PG" -g "$RG" -l "$1" \
      --tier Burstable --sku-name Standard_B1ms --storage-size 32 --version 16 \
      --admin-user "$PG_ADMIN" --admin-password "$PG_PASSWORD" \
      --public-access 0.0.0.0 --yes --only-show-errors >/dev/null
  } 2>&1
}
if ! az postgres flexible-server show -n "$PG" -g "$RG" >/dev/null 2>&1; then
  # New subscriptions often can't create the smallest size in every region, so
  # try the resource group's region first, then nearby ones. The database can
  # sit in a different region from the apps; a review link doesn't notice.
  PG_CREATED=""
  for pg_location in ${PG_LOCATIONS:-$LOCATION centralus eastus westus3 westus2 southcentralus northcentralus canadacentral}; do
    echo "Trying region $pg_location"
    if PG_ERROR=$(create_server "$pg_location"); then
      PG_CREATED="$pg_location"
      break
    fi
    if grep -qi 'name is already used' <<<"$PG_ERROR"; then
      # Held by the attempt in the previous region; take a fresh name and retry here.
      PG="uw-workbench-review-${SUFFIX}-$(openssl rand -hex 2)"
      az group update -n "$RG" --set "tags.pgname=$PG" --only-show-errors >/dev/null
      echo "  That server name is held by an earlier attempt; using $PG instead."
      if PG_ERROR=$(create_server "$pg_location"); then
        PG_CREATED="$pg_location"
        break
      fi
    fi
    if ! grep -qiE 'SkuNotAvailable|not (supported|available)|restricted|LocationIsOfferRestricted|quota' <<<"$PG_ERROR"; then
      echo "$PG_ERROR" >&2
      exit 1
    fi
    echo "  Not offered to this subscription there."
  done
  if [ -z "$PG_CREATED" ]; then
    echo "No region offered the smallest PostgreSQL size. Rerun with, for example:" >&2
    echo "  PG_LOCATIONS=\"westeurope uksouth\" bash setup-review-links.sh" >&2
    exit 1
  fi
  echo "Created in $PG_CREATED"
fi
# The workbench stores map points (PostGIS). Azure lets the database create only the
# extensions listed here; the app's first migration then switches it on.
az postgres flexible-server parameter set -g "$RG" --server-name "$PG" --name azure.extensions \
  --value POSTGIS --only-show-errors >/dev/null

step "Anthropic API key (optional)"
if az keyvault secret show --vault-name "$KV" -n anthropic-api-key >/dev/null 2>&1; then
  echo "Already saved. To replace it: az keyvault secret set --vault-name $KV -n anthropic-api-key --value <key>"
else
  echo "Paste an Anthropic API key so review links can read broker emails and documents,"
  echo "or press Enter to skip (emails are then stored and wait for a person)."
  echo "Use a separate key with a low monthly spending limit: anyone with a link can use it."
  read -rsp "Key (hidden as you type): " ANTHROPIC_KEY </dev/tty || ANTHROPIC_KEY=""
  echo
  if [ -n "$ANTHROPIC_KEY" ]; then
    retry az keyvault secret set --vault-name "$KV" -n anthropic-api-key --value "$ANTHROPIC_KEY"
  fi
fi

step "Container registry $ACR"
if ! az acr show -n "$ACR" >/dev/null 2>&1; then
  az acr create -n "$ACR" -g "$RG" -l "$LOCATION" --sku Basic --only-show-errors >/dev/null
fi
ACR_ID=$(az acr show -n "$ACR" --query id -o tsv)

step "Storage account $STORAGE (uploaded emails and documents)"
if ! az storage account show -n "$STORAGE" -g "$RG" >/dev/null 2>&1; then
  az storage account create -n "$STORAGE" -g "$RG" -l "$LOCATION" --sku Standard_LRS \
    --kind StorageV2 --min-tls-version TLS1_2 --allow-blob-public-access false \
    --allow-shared-key-access false --only-show-errors >/dev/null
fi
STORAGE_ID=$(az storage account show -n "$STORAGE" -g "$RG" --query id -o tsv)

step "Container Apps environment"
# Our own environment if this subscription has room for one. If it may hold only one
# and another project's already exists, the apps join that one instead: everything
# else stays in this resource group, and GitHub Actions gets only the right to place
# apps in it (see the GitHub step). Set SHARED_ENV_ID to choose an environment.
ENV_ID=""
if az containerapp env show -n "$ENV_NAME" -g "$RG" >/dev/null 2>&1; then
  ENV_ID=$(az containerapp env show -n "$ENV_NAME" -g "$RG" --query id -o tsv --only-show-errors)
elif [ -n "${SHARED_ENV_ID:-}" ]; then
  ENV_ID="$SHARED_ENV_ID"
else
  # A subscription may hold only one environment per region, and another project's
  # can already use the resource group's region. Try nearby regions in turn, starting
  # with the database's. The apps, the registry and the database needn't share a region.
  PG_REGION=$(az postgres flexible-server show -n "$PG" -g "$RG" --query location -o tsv | tr -d ' ' | tr '[:upper:]' '[:lower:]')
  for env_location in ${ENV_LOCATIONS:-$PG_REGION $LOCATION centralus eastus westus3 westus2 southcentralus northcentralus canadacentral}; do
    echo "Trying region $env_location"
    if ENV_ERROR=$({ az containerapp env create -n "$ENV_NAME" -g "$RG" -l "$env_location" \
      --only-show-errors >/dev/null; } 2>&1); then
      ENV_ID=$(az containerapp env show -n "$ENV_NAME" -g "$RG" --query id -o tsv)
      echo "Created in $env_location"
      break
    fi
    if grep -qi 'MaxNumberOfGlobalEnvironments' <<<"$ENV_ERROR"; then
      echo "  This subscription may hold only one environment, and it already has one."
      break
    fi
    if ! grep -qiE 'MaxNumberOfRegionalEnvironments|not (supported|available)|restricted|LocationIsOfferRestricted|quota' <<<"$ENV_ERROR"; then
      echo "$ENV_ERROR" >&2
      exit 1
    fi
    echo "  Not available to this subscription there."
  done
  if [ -z "$ENV_ID" ]; then
    EXISTING=$(az containerapp env list --query "[].id" -o tsv --only-show-errors)
    if [ "$(grep -c . <<<"$EXISTING")" != "1" ]; then
      echo "Couldn't create an environment, and there isn't exactly one to share. Rerun with" >&2
      echo "SHARED_ENV_ID set to the one to use (az containerapp env list --query [].id)." >&2
      exit 1
    fi
    ENV_ID="$EXISTING"
  fi
fi
ENV_ID=$(az containerapp env show --ids "$ENV_ID" --query id -o tsv --only-show-errors)
SHARED=false
case "${ENV_ID,,}" in
  "${RG_ID,,}"/*) ;;
  *) SHARED=true ;;
esac
if [ "$SHARED" = true ]; then
  echo "Sharing $(basename "$ENV_ID") in resource group $(cut -d/ -f5 <<<"$ENV_ID"), region $(az containerapp env show --ids "$ENV_ID" --query location -o tsv --only-show-errors)."
  echo "The apps run there; everything else stays in $RG."
fi

step "Identity the apps use to pull their images and keep documents"
if ! az identity show -n "$IDENTITY" -g "$RG" >/dev/null 2>&1; then
  az identity create -n "$IDENTITY" -g "$RG" -l "$LOCATION" >/dev/null
fi
IDENTITY_PRINCIPAL=$(az identity show -n "$IDENTITY" -g "$RG" --query principalId -o tsv)
assign_role "$IDENTITY_PRINCIPAL" ServicePrincipal AcrPull "$ACR_ID"
assign_role "$IDENTITY_PRINCIPAL" ServicePrincipal "Storage Blob Data Contributor" "$STORAGE_ID"

step "Sign-in for this repository's GitHub Actions (no password stored anywhere)"
APP_ID=$(az ad app list --display-name "$GH_APP" --query "[0].appId" -o tsv)
if [ -z "$APP_ID" ]; then
  APP_ID=$(az ad app create --display-name "$GH_APP" --query appId -o tsv)
fi
if ! az ad sp show --id "$APP_ID" >/dev/null 2>&1; then
  az ad sp create --id "$APP_ID" >/dev/null
fi
SP_ID=$(az ad sp show --id "$APP_ID" --query id -o tsv)
# GitHub's sign-in token for this repository names only the repository, so the
# trust covers every milestone branch.
gh api -X PUT "repos/$REPO/actions/oidc/customization/sub" \
  -F use_default=false -f "include_claim_keys[]=repo" >/dev/null
# GitHub writes the repository either by name or, on newer accounts, with the
# owner's and repository's fixed numeric IDs (so a renamed or re-created
# repository can't inherit the trust). Trust both spellings of this repository.
REPO_IDS=$(gh api "repos/$REPO" --jq '"\(.owner.login)@\(.owner.id)/\(.name)@\(.id)"')
add_credential() {
  local name="$1" subject="$2" existing
  existing=$(az ad app federated-credential list --id "$APP_ID" \
    --query "[?subject=='$subject'] | length(@)" -o tsv)
  if [ "$existing" = "0" ]; then
    az ad app federated-credential create --id "$APP_ID" --parameters "{
      \"name\": \"$name\",
      \"issuer\": \"https://token.actions.githubusercontent.com\",
      \"subject\": \"$subject\",
      \"audiences\": [\"api://AzureADTokenExchange\"]
    }" >/dev/null
  fi
}
add_credential github-review-links "repo:$REPO"
add_credential github-review-links-ids "repo:$REPO_IDS"
# Everything it may change is inside this resource group.
assign_role "$SP_ID" ServicePrincipal Contributor "$RG_ID"
assign_role "$SP_ID" ServicePrincipal AcrPush "$ACR_ID"
assign_role "$SP_ID" ServicePrincipal "Key Vault Secrets User" "$KV_ID"
# Creates each milestone's document folder and removes the test twin's.
assign_role "$SP_ID" ServicePrincipal "Storage Blob Data Contributor" "$STORAGE_ID"
if [ "$SHARED" = true ]; then
  # On another project's environment it may only read it and place apps in it: it
  # cannot change or delete the environment, or anything else of that project.
  JOIN_ROLE="Container Apps environment joiner (UW-Workbench review links)"
  if [ -z "$(az role definition list --name "$JOIN_ROLE" --custom-role-only true --query "[].id" -o tsv)" ]; then
    az role definition create --only-show-errors --role-definition "{
      \"Name\": \"$JOIN_ROLE\",
      \"Description\": \"Read a Container Apps environment and place apps in it. Nothing else.\",
      \"Actions\": [\"Microsoft.App/managedEnvironments/read\", \"Microsoft.App/managedEnvironments/join/action\"],
      \"AssignableScopes\": [\"$ENV_ID\"]
    }" >/dev/null
  fi
  # A new role takes a minute or two to be usable; assign_role waits for it.
  assign_role "$SP_ID" ServicePrincipal "$JOIN_ROLE" "$ENV_ID"
fi

step "Saving the names in GitHub (repository variables; none of them is a secret)"
set_var() { gh variable set "$1" --repo "$REPO" --body "$2" >/dev/null; }
set_var AZURE_CLIENT_ID "$APP_ID"
set_var AZURE_TENANT_ID "$TENANT_ID"
set_var AZURE_SUBSCRIPTION_ID "$SUBSCRIPTION_ID"
set_var AZURE_RESOURCE_GROUP "$RG"
set_var AZURE_REGISTRY "$ACR"
set_var AZURE_CONTAINERAPPS_ENV_ID "$ENV_ID"
set_var AZURE_POSTGRES_SERVER "$PG"
set_var AZURE_KEY_VAULT "$KV"
set_var AZURE_APPS_IDENTITY "$IDENTITY"
set_var AZURE_STORAGE_ACCOUNT "$STORAGE"

step "Done"
echo "Review links are set up. Tell Claude, and it will publish the link for the current milestone."
echo "Set a budget alert if you haven't: Azure portal > Cost Management > Budgets (for example \$30/month)."
