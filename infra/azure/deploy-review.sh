#!/usr/bin/env bash
# Publishes one milestone of the underwriting workbench as a review link on Azure
# ("Review links" in docs/plan.md). Run by .github/workflows/review-link.yml after
# it has signed in to Azure; the AZURE_* variables come from setup-review-links.sh.
#
#   infra/azure/deploy-review.sh m1 <commit SHA>
#
# Each milestone gets its own app (uw-workbench-m1, uw-workbench-m2, …), its own
# database and its own document folder, so earlier milestones keep working at
# their links. Every push to a milestone's branch updates that milestone's app.
set -euo pipefail

MILESTONE="${1:?usage: deploy-review.sh <milestone, e.g. m1> <commit SHA>}"
SHA="${2:?usage: deploy-review.sh <milestone> <commit SHA>}"
: "${AZURE_RESOURCE_GROUP:?}" "${AZURE_REGISTRY:?}" "${AZURE_CONTAINERAPPS_ENV_ID:?}"
: "${AZURE_POSTGRES_SERVER:?}" "${AZURE_KEY_VAULT:?}" "${AZURE_APPS_IDENTITY:?}"
: "${AZURE_STORAGE_ACCOUNT:?}"

# "m1-verify" is a throwaway twin the browser tests run against, so they never
# change the data reviewers see at the real link.
if ! [[ "$MILESTONE" =~ ^m[0-9]+[a-z]?(-verify)?$ ]]; then
  echo "Milestone must look like m1, m10b or m1-verify, not '$MILESTONE'" >&2
  exit 1
fi
TWIN=false
if [[ "$MILESTONE" == *-verify ]]; then TWIN=true; fi
RG="$AZURE_RESOURCE_GROUP"
APP="uw-workbench-${MILESTONE}"
DB="uw_workbench_${MILESTONE//-/_}"
DOCUMENTS="documents-${MILESTONE}"

step() { printf '\n== %s\n' "$*"; }

az extension add --name containerapp --upgrade --only-show-errors >/dev/null

step "Building the images for $SHA"
REGISTRY=$(az acr show -n "$AZURE_REGISTRY" --query loginServer -o tsv)
az acr login -n "$AZURE_REGISTRY" --only-show-errors
API_IMAGE="$REGISTRY/uw-workbench-api:$SHA"
WEB_IMAGE="$REGISTRY/uw-workbench-web:$SHA"
if az acr manifest show -r "$AZURE_REGISTRY" -n "uw-workbench-api:$SHA" >/dev/null 2>&1 &&
  az acr manifest show -r "$AZURE_REGISTRY" -n "uw-workbench-web:$SHA" >/dev/null 2>&1; then
  echo "Already built."
else
  docker build -f api/Dockerfile -t "$API_IMAGE" .
  docker build -f web/Dockerfile.static -t "$WEB_IMAGE" web
  docker push "$API_IMAGE"
  docker push "$WEB_IMAGE"
fi

step "Database $DB"
if ! az postgres flexible-server db show -g "$RG" --server-name "$AZURE_POSTGRES_SERVER" \
  --name "$DB" >/dev/null 2>&1; then
  az postgres flexible-server db create -g "$RG" --server-name "$AZURE_POSTGRES_SERVER" \
    --name "$DB" --only-show-errors >/dev/null
fi
PG_HOST=$(az postgres flexible-server show -g "$RG" -n "$AZURE_POSTGRES_SERVER" \
  --query fullyQualifiedDomainName -o tsv)
PG_USER=$(az postgres flexible-server show -g "$RG" -n "$AZURE_POSTGRES_SERVER" \
  --query administratorLogin -o tsv)
kv_secret() {
  az keyvault secret show --vault-name "$AZURE_KEY_VAULT" -n "$1" --query value -o tsv 2>/dev/null || true
}
PG_PASSWORD=$(kv_secret postgres-admin-password)
echo "::add-mask::$PG_PASSWORD"
DATABASE_URL="postgresql+psycopg://${PG_USER}:${PG_PASSWORD}@${PG_HOST}:5432/${DB}?sslmode=require"
SESSION_SECRET=$(kv_secret session-secret)
if [ -z "$SESSION_SECRET" ]; then
  echo "Key Vault has no session-secret; run setup-review-links.sh again." >&2
  exit 1
fi
echo "::add-mask::$SESSION_SECRET"
# The test twin never gets the key: automated browser tests must not call (or pay
# for) a real language model. Without one, emails are stored and wait for a person.
ANTHROPIC_API_KEY=""
if [ "$TWIN" = false ]; then ANTHROPIC_API_KEY=$(kv_secret anthropic-api-key); fi
if [ -n "$ANTHROPIC_API_KEY" ]; then echo "::add-mask::$ANTHROPIC_API_KEY"; fi
# The real link opens with the sample broker emails already taken in; the twin does
# not, so the browser tests start from the seeded book alone.
SAMPLE_INBOX=true
if [ "$TWIN" = true ]; then SAMPLE_INBOX=false; fi

step "Document folder $DOCUMENTS"
STORAGE_URL=$(az storage account show -n "$AZURE_STORAGE_ACCOUNT" -g "$RG" \
  --query primaryEndpoints.blob -o tsv)
# Role assignments made by the setup script can take a few minutes to apply.
CREATED=""
for _ in $(seq 1 20); do
  if az storage container create --account-name "$AZURE_STORAGE_ACCOUNT" --auth-mode login \
    --name "$DOCUMENTS" --only-show-errors >/dev/null 2>&1; then
    CREATED=yes
    break
  fi
  sleep 15
done
if [ -z "$CREATED" ]; then
  az storage container create --account-name "$AZURE_STORAGE_ACCOUNT" --auth-mode login \
    --name "$DOCUMENTS" --only-show-errors >/dev/null
fi

step "Deploying $APP"
# The environment can be another project's (setup-review-links.sh explains when), in
# another resource group and region; the app itself always lives in this resource group,
# in its environment's region.
ENV_ID="$AZURE_CONTAINERAPPS_ENV_ID"
LOCATION=$(az containerapp env show --ids "$ENV_ID" --query location -o tsv --only-show-errors)
IDENTITY_ID=$(az identity show -n "$AZURE_APPS_IDENTITY" -g "$RG" --query id -o tsv)
IDENTITY_CLIENT_ID=$(az identity show -n "$AZURE_APPS_IDENTITY" -g "$RG" --query clientId -o tsv)

# The app definition holds secrets, so it lives only in the runner's temp folder.
# It goes straight to Azure's API (the CLI's YAML path rejects valid definitions).
SPEC=$(mktemp "${RUNNER_TEMP:-/tmp}/uw-workbench-app-XXXXXX.json")
trap 'rm -f "$SPEC"' EXIT
jq -n \
  --arg location "$LOCATION" --arg envId "$ENV_ID" --arg identity "$IDENTITY_ID" \
  --arg identityClientId "$IDENTITY_CLIENT_ID" \
  --arg registry "$REGISTRY" --arg webImage "$WEB_IMAGE" --arg apiImage "$API_IMAGE" \
  --arg databaseUrl "$DATABASE_URL" --arg sessionSecret "$SESSION_SECRET" \
  --arg anthropicKey "$ANTHROPIC_API_KEY" \
  --arg storageUrl "$STORAGE_URL" --arg documents "$DOCUMENTS" \
  --arg sampleInbox "$SAMPLE_INBOX" '
  {
    location: $location,
    identity: { type: "UserAssigned", userAssignedIdentities: { ($identity): {} } },
    properties: {
      managedEnvironmentId: $envId,
      configuration: {
        activeRevisionsMode: "Single",
        ingress: { external: true, targetPort: 8080, transport: "auto" },
        registries: [ { server: $registry, identity: $identity } ],
        secrets: ([
          { name: "database-url", value: $databaseUrl },
          { name: "session-secret", value: $sessionSecret }
        ] + (if $anthropicKey == "" then [] else [ { name: "anthropic-api-key", value: $anthropicKey } ] end))
      },
      template: {
        containers: [
          # nginx serves the web app and passes /api to the API beside it.
          {
            name: "web", image: $webImage,
            resources: { cpu: 0.25, memory: "0.5Gi" },
            env: [ { name: "API_UPSTREAM", value: "http://localhost:8000" } ],
            # No visitor is sent to the app until the API answers through nginx. The
            # first start migrates and seeds the database, which takes a minute or two.
            probes: [ {
              type: "Readiness",
              httpGet: { path: "/api/health", port: 8080 },
              initialDelaySeconds: 5, periodSeconds: 5, failureThreshold: 48
            } ]
          },
          # The API migrates the database and seeds the synthetic book if it is empty,
          # then serves. It reads documents in the background.
          {
            name: "api", image: $apiImage,
            resources: { cpu: 0.75, memory: "1.5Gi" },
            env: ([
              { name: "DATABASE_URL", secretRef: "database-url" },
              { name: "SESSION_SECRET", secretRef: "session-secret" },
              { name: "AZURE_STORAGE_ACCOUNT_URL", value: $storageUrl },
              { name: "AZURE_STORAGE_CONTAINER", value: $documents },
              { name: "AZURE_CLIENT_ID", value: $identityClientId },
              { name: "MODEL_MODE", value: "live" },
              { name: "INTAKE_RESUME_ON_START", value: "true" },
              { name: "SAMPLE_INBOX_ON_FIRST_START", value: $sampleInbox }
            ] + (if $anthropicKey == "" then [] else [ { name: "ANTHROPIC_API_KEY", secretRef: "anthropic-api-key" } ] end))
          }
        ],
        # Sleeps when nobody is using it; wakes on the next visit.
        scale: { minReplicas: 0, maxReplicas: 1 }
      }
    }
  }' >"$SPEC"

SUBSCRIPTION_ID=$(az account show --query id -o tsv)
# An app cannot move to another environment. If setup has moved the links to a new
# one, the app is replaced, and its link changes address.
CURRENT_ENV=$(az containerapp show -n "$APP" -g "$RG" --query properties.managedEnvironmentId -o tsv 2>/dev/null || true)
if [ -n "$CURRENT_ENV" ] && [ "${CURRENT_ENV,,}" != "${ENV_ID,,}" ]; then
  echo "Moving $APP to the new environment; its link changes address."
  az containerapp delete -n "$APP" -g "$RG" --yes --only-show-errors
fi
APP_URI="https://management.azure.com/subscriptions/$SUBSCRIPTION_ID/resourceGroups/$RG/providers/Microsoft.App/containerApps/$APP?api-version=2024-03-01"
az rest --method put --uri "$APP_URI" --body "@$SPEC" --headers "Content-Type=application/json" \
  --only-show-errors >/dev/null

# Wait for Azure to finish rolling out the new version.
STATE=""
for _ in $(seq 1 60); do
  STATE=$(az rest --method get --uri "$APP_URI" --query properties.provisioningState -o tsv)
  case "$STATE" in
    Succeeded) break ;;
    Failed | Canceled)
      echo "Azure could not deploy $APP (state: $STATE)." >&2
      az containerapp revision list -n "$APP" -g "$RG" \
        --query "[].{revision:name, state:properties.runningState, health:properties.healthState}" -o table >&2 || true
      exit 1 ;;
  esac
  sleep 10
done
if [ "$STATE" != "Succeeded" ]; then
  echo "Timed out waiting for $APP (state: $STATE)." >&2
  exit 1
fi

URL="https://$(az containerapp show -n "$APP" -g "$RG" --query properties.configuration.ingress.fqdn -o tsv)"
echo "Review link for $MILESTONE: $URL"

# A green build means the link works: wake the app, check the API answers through
# the web container with its database and document storage, and that a demo
# account can sign in.
step "Checking the link answers"
HEALTH=""
for _ in $(seq 1 36); do
  HEALTH=$(curl -fsS -m 20 "$URL/api/health" 2>/dev/null || true)
  if [ -n "$HEALTH" ] && [ "$(jq -r '.database + "/" + .storage' <<<"$HEALTH")" = "ok/ok" ]; then
    break
  fi
  sleep 10
done
if [ "$(jq -r '.database + "/" + .storage' <<<"${HEALTH:-"{}"}" 2>/dev/null)" != "ok/ok" ]; then
  echo "The app didn't answer with a working database and storage within 6 minutes." >&2
  echo "Last answer from $URL/api/health: ${HEALTH:-none}" >&2
  az containerapp logs show -n "$APP" -g "$RG" --container api --tail 50 --format text >&2 || true
  exit 1
fi
MODEL=$(jq -r '.model' <<<"$HEALTH")
SIGN_IN=$(curl -sS -m 20 -o /dev/null -w '%{http_code}' -X POST "$URL/api/auth/dev-login" \
  -H 'content-type: application/json' -d '{"email":"dexter.lindgren@quillfeather.example"}')
if [ "$SIGN_IN" != "200" ]; then
  echo "The demo account couldn't sign in (HTTP $SIGN_IN)." >&2
  exit 1
fi
echo "The app answers, its database and storage work, and a demo account signs in."
if [ -n "${GITHUB_OUTPUT:-}" ]; then echo "url=$URL" >>"$GITHUB_OUTPUT"; fi
if [ -n "${GITHUB_STEP_SUMMARY:-}" ] && [ "$TWIN" = false ]; then
  if [ "$MODEL" = "configured" ]; then
    READING="Reads broker emails and documents with Claude. The sample emails are read on its first start, which takes several minutes; refresh the Intake page to watch."
  else
    READING="No Anthropic key is saved, so uploaded emails are stored and wait for a person. Add one with: az keyvault secret set --vault-name $AZURE_KEY_VAULT -n anthropic-api-key --value <key>, then push again."
  fi
  {
    echo "### Review link for ${MILESTONE^^}"
    echo
    echo "$URL"
    echo
    echo "Built from commit \`$SHA\`. Pick any of the synthetic demo users to sign in (no password); the README lists what each role can do. It sleeps when unused and wakes on the next visit, which takes up to a minute."
    echo
    echo "$READING"
  } >>"$GITHUB_STEP_SUMMARY"
fi
