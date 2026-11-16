#!/usr/bin/env bash
# Publishes one review link of the underwriting workbench on Azure (plan section 11,
# Step 1). Run by .github/workflows/review-link.yml after it has signed in to Azure;
# the AZURE_* variables come from setup-review-links.sh, the GATE_* ones from
# setup-review-gate.sh.
#
#   infra/azure/deploy-review.sh main <commit SHA>         # the standing link for main
#   infra/azure/deploy-review.sh m2a <commit SHA>          # a lane's link
#   infra/azure/deploy-review.sh m2a-verify <commit SHA>   # its throwaway test twin
#
# Each link is one Container App (nginx and the API) with its own database and
# document folder. A link is gated: Azure's sign-in layer in front of both containers
# lets in only the people named in GATE_ALLOWED_OBJECT_IDS, on every path. A test
# twin is not gated; it answers only the runner's address and never gets a model key.
#
# Order on first creation: create the app reachable only from the runner's address;
# check it answers and a demo account signs in; apply the gate and confirm it refuses
# a request without a gate session; then lift the address restriction. If any step
# fails, the app is deleted.
# Order on every later push: restrict to the runner's address; add the new version
# beside the running one, with no traffic; apply the gate again; check the new version
# through the gate; then move the traffic to it and lift the restriction. If any step
# fails, the traffic stays on the version that was running, and the restriction is
# lifted again.
# The gate's settings are written by this script on every push, with the app's own.
set -euo pipefail

LINK="${1:?usage: deploy-review.sh <main | m2a | m2a-verify> <commit SHA>}"
SHA="${2:?usage: deploy-review.sh <link> <commit SHA>}"
: "${AZURE_RESOURCE_GROUP:?}" "${AZURE_REGISTRY:?}" "${AZURE_CONTAINERAPPS_ENV_ID:?}"
: "${AZURE_POSTGRES_SERVER:?}" "${AZURE_KEY_VAULT:?}" "${AZURE_APPS_IDENTITY:?}"
: "${AZURE_STORAGE_ACCOUNT:?}"

if ! [[ "$LINK" =~ ^(main|m[0-9]+[a-z]?)(-verify)?$ ]]; then
  echo "A link is main or a lane code (m2a, m10b), optionally with -verify; not '$LINK'." >&2
  exit 1
fi
TWIN=false
if [[ "$LINK" == *-verify ]]; then TWIN=true; fi
if [ "$TWIN" = false ]; then
  : "${GATE_CLIENT_ID:?run infra/azure/setup-review-gate.sh first}"
  : "${GATE_ALLOWED_OBJECT_IDS:?run infra/azure/setup-review-gate.sh first}"
fi
RG="$AZURE_RESOURCE_GROUP"
APP="uw-workbench-${LINK}"
DB="uw_workbench_${LINK//-/_}"
DOCUMENTS="documents-${LINK}"

step() { printf '\n== %s\n' "$*"; }
fail() {
  echo "$*" >&2
  exit 1
}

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
[ -n "$SESSION_SECRET" ] || fail "Key Vault has no session-secret; run setup-review-links.sh again."
echo "::add-mask::$SESSION_SECRET"
GATE_SECRET=""
if [ "$TWIN" = false ]; then
  GATE_SECRET=$(kv_secret gate-client-secret)
  [ -n "$GATE_SECRET" ] || fail "Key Vault has no gate-client-secret; run setup-review-gate.sh."
  echo "::add-mask::$GATE_SECRET"
fi

# The model key goes only to the links named in REVIEW_MODEL_KEY_LINKS (main unless set
# otherwise; a lane's work order says whether its link needs it), never to a test twin:
# automated browser tests must not call (or pay for) a real model.
ANTHROPIC_API_KEY=""
if [ "$TWIN" = false ] && [[ " ${REVIEW_MODEL_KEY_LINKS:-main} " == *" $LINK "* ]]; then
  ANTHROPIC_API_KEY=$(kv_secret anthropic-api-key)
fi
if [ -n "$ANTHROPIC_API_KEY" ]; then echo "::add-mask::$ANTHROPIC_API_KEY"; fi
# Only main takes in the sample broker emails, on its first start, and only with the
# model key, so they are read rather than left waiting.
SAMPLE_INBOX=false
if [ "$LINK" = main ] && [ -n "$ANTHROPIC_API_KEY" ]; then SAMPLE_INBOX=true; fi
# The central mailbox (setup-mailbox.sh) is watched by one link only, so two links never
# take the same email. Never by a test twin.
MAILBOX=""
GRAPH_SECRET=""
if [ "$TWIN" = false ] && [ -n "${INTAKE_MAILBOX:-}" ] &&
  [ "${INTAKE_MAILBOX_MILESTONE:-}" = "$LINK" ]; then
  GRAPH_SECRET=$(kv_secret graph-client-secret)
  if [ -n "$GRAPH_SECRET" ] && [ -n "${GRAPH_TENANT_ID:-}" ] && [ -n "${GRAPH_CLIENT_ID:-}" ]; then
    echo "::add-mask::$GRAPH_SECRET"
    MAILBOX="$INTAKE_MAILBOX"
  else
    echo "INTAKE_MAILBOX is set but its sign-in is incomplete; run setup-mailbox.sh again." >&2
  fi
fi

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

# The environment can be another project's (setup-review-links.sh explains when), in
# another resource group and region; the app itself always lives in this resource group,
# in its environment's region.
ENV_ID="$AZURE_CONTAINERAPPS_ENV_ID"
LOCATION=$(az containerapp env show --ids "$ENV_ID" --query location -o tsv --only-show-errors)
ENV_DOMAIN=$(az containerapp env show --ids "$ENV_ID" --query properties.defaultDomain -o tsv --only-show-errors)
IDENTITY_ID=$(az identity show -n "$AZURE_APPS_IDENTITY" -g "$RG" --query id -o tsv)
IDENTITY_CLIENT_ID=$(az identity show -n "$AZURE_APPS_IDENTITY" -g "$RG" --query clientId -o tsv)
SUBSCRIPTION_ID=$(az account show --query id -o tsv)
TENANT_ID=$(az account show --query tenantId -o tsv)
APP_URI="https://management.azure.com/subscriptions/$SUBSCRIPTION_ID/resourceGroups/$RG/providers/Microsoft.App/containerApps/$APP"
API_VERSION="api-version=2024-03-01"
URL="https://$APP.$ENV_DOMAIN"

# The runner's own address, which alone may reach the app while it is checked.
RUNNER_IP=$(curl -4 -fsS -m 20 https://api.ipify.org)
[[ "$RUNNER_IP" =~ ^[0-9]+(\.[0-9]+){3}$ ]] || fail "Could not find the runner's address (got '$RUNNER_IP')."
echo "The runner's address is $RUNNER_IP."

# An app cannot move to another environment. If setup has moved the links to a new one,
# the app is replaced, and its link changes address.
CURRENT_ENV=$(az rest --method get --uri "$APP_URI?$API_VERSION" \
  --query properties.managedEnvironmentId -o tsv 2>/dev/null || true)
if [ -n "$CURRENT_ENV" ] && [ "${CURRENT_ENV,,}" != "${ENV_ID,,}" ]; then
  echo "Moving $APP to the new environment; its link changes address."
  az containerapp delete -n "$APP" -g "$RG" --yes --only-show-errors
  CURRENT_ENV=""
fi
FIRST=true
RUNNING=""
if [ -n "$CURRENT_ENV" ]; then
  FIRST=false
  # The version taking the traffic now, which keeps it until the new one has passed.
  RUNNING=$(az rest --method get --uri "$APP_URI?$API_VERSION" \
    --query "properties.configuration.ingress.traffic[?weight > \`0\`].revisionName | [0]" -o tsv)
  if [ -z "$RUNNING" ] || [ "$RUNNING" = "None" ]; then
    RUNNING=$(az rest --method get --uri "$APP_URI?$API_VERSION" \
      --query properties.latestReadyRevisionName -o tsv)
  fi
fi
# Each push makes a new version with its own name.
SUFFIX="g${SHA:0:7}-$(date +%s | tail -c 7)"
NEW="$APP--$SUFFIX"

# The app definition holds secrets, so it lives only in the runner's temp folder. It
# goes straight to Azure's API (the CLI's YAML path rejects valid definitions).
WORK=$(mktemp -d "${RUNNER_TEMP:-/tmp}/uw-workbench-XXXXXX")
trap 'rm -rf "$WORK"' EXIT  # replaced below by one that also rolls back

# write_spec <runner-only true|false> <revision taking the traffic, or "latest">
write_spec() {
  jq -n \
    --arg location "$LOCATION" --arg envId "$ENV_ID" --arg identity "$IDENTITY_ID" \
    --arg identityClientId "$IDENTITY_CLIENT_ID" \
    --arg registry "$REGISTRY" --arg webImage "$WEB_IMAGE" --arg apiImage "$API_IMAGE" \
    --arg databaseUrl "$DATABASE_URL" --arg sessionSecret "$SESSION_SECRET" \
    --arg anthropicKey "$ANTHROPIC_API_KEY" --arg gateSecret "$GATE_SECRET" \
    --arg storageUrl "$STORAGE_URL" --arg documents "$DOCUMENTS" \
    --arg sampleInbox "$SAMPLE_INBOX" --arg mailbox "$MAILBOX" \
    --arg suffix "$SUFFIX" --arg runnerIp "$RUNNER_IP" \
    --argjson restricted "$1" --arg traffic "$2" '
  {
    location: $location,
    identity: { type: "UserAssigned", userAssignedIdentities: { ($identity): {} } },
    properties: {
      managedEnvironmentId: $envId,
      configuration: {
        # Two versions side by side while a new one is checked; the traffic moves when
        # it has passed.
        activeRevisionsMode: "Multiple",
        ingress: {
          external: true, targetPort: 8080, transport: "auto", allowInsecure: false,
          traffic: (if $traffic == "latest" then [ { latestRevision: true, weight: 100 } ]
                    else [ { revisionName: $traffic, weight: 100 } ] end),
          ipSecurityRestrictions: (if $restricted then [ {
            name: "runner-only", description: "Only the build checking this version",
            ipAddressRange: ($runnerIp + "/32"), action: "Allow"
          } ] else [] end)
        },
        registries: [ { server: $registry, identity: $identity } ],
        secrets: ([
          { name: "database-url", value: $databaseUrl },
          { name: "session-secret", value: $sessionSecret }
        ] + (if $anthropicKey == "" then [] else [ { name: "anthropic-api-key", value: $anthropicKey } ] end)
          # Read by the gate (authConfigs/current, written below).
          + (if $gateSecret == "" then [] else [ { name: "gate-client-secret", value: $gateSecret } ] end))
      },
      template: {
        revisionSuffix: $suffix,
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
            ] + (if $anthropicKey == "" then [] else [ { name: "ANTHROPIC_API_KEY", secretRef: "anthropic-api-key" } ] end)
              # The app only shows the mailbox and its last check; the job reads it.
              + (if $mailbox == "" then [] else [ { name: "INTAKE_MAILBOX", value: $mailbox } ] end))
          }
        ],
        # Sleeps when nobody is using it; wakes on the next visit.
        scale: { minReplicas: 0, maxReplicas: 1 }
      }
    }
  }' >"$WORK/app.json"
}

# Azure's sign-in layer: every path of the app needs a session with the gate, which only
# the people (and the build) in GATE_ALLOWED_OBJECT_IDS can have.
write_gate() {
  jq -n --arg tenant "$TENANT_ID" --arg client "$GATE_CLIENT_ID" \
    --arg allowed "$GATE_ALLOWED_OBJECT_IDS" '
  {
    properties: {
      platform: { enabled: true },
      globalValidation: {
        unauthenticatedClientAction: "RedirectToLoginPage",
        redirectToProvider: "azureactivedirectory"
      },
      httpSettings: { requireHttps: true },
      identityProviders: {
        azureActiveDirectory: {
          enabled: true,
          registration: {
            clientId: $client,
            clientSecretSettingName: "gate-client-secret",
            openIdIssuer: ("https://login.microsoftonline.com/" + $tenant + "/v2.0")
          },
          validation: {
            allowedAudiences: [ $client, ("api://" + $client) ],
            defaultAuthorizationPolicy: {
              allowedPrincipals: { identities: ($allowed | split(",") | map(select(. != ""))) }
            }
          }
        }
      }
    }
  }' >"$WORK/gate.json"
}

put_app() {
  az rest --method put --uri "$APP_URI?$API_VERSION" --body "@$WORK/app.json" \
    --headers "Content-Type=application/json" --only-show-errors >/dev/null
  local state=""
  for _ in $(seq 1 60); do
    state=$(az rest --method get --uri "$APP_URI?$API_VERSION" --query properties.provisioningState -o tsv)
    case "$state" in
      Succeeded) return 0 ;;
      Failed | Canceled) echo "Azure could not deploy $APP (state: $state)." >&2; return 1 ;;
    esac
    sleep 10
  done
  echo "Timed out waiting for $APP (state: $state)." >&2
  return 1
}

put_gate() {
  write_gate
  az rest --method put --uri "$APP_URI/authConfigs/current?$API_VERSION" --body "@$WORK/gate.json" \
    --headers "Content-Type=application/json" --only-show-errors >/dev/null
}

# The link's sign-in return address on the gate. Every link's build edits the same list,
# so after writing it reads it back a few times, and adds it again if another build's
# write has just replaced it.
register_return_address() {
  local callback="$URL/.auth/login/aad/callback" object uris
  object=$(az ad app show --id "$GATE_CLIENT_ID" --query id -o tsv)
  for _ in 1 2 3 4 5; do
    uris=$(az ad app show --id "$GATE_CLIENT_ID" --query "web.redirectUris" -o json)
    if jq -e --arg c "$callback" 'index($c)' <<<"$uris" >/dev/null; then
      sleep $((5 + RANDOM % 10))
      uris=$(az ad app show --id "$GATE_CLIENT_ID" --query "web.redirectUris" -o json)
      if jq -e --arg c "$callback" 'index($c)' <<<"$uris" >/dev/null; then return 0; fi
    fi
    az rest --method patch --uri "https://graph.microsoft.com/v1.0/applications/$object" \
      --headers "Content-Type=application/json" --only-show-errors \
      --body "$(jq -c --arg c "$callback" '{web: {redirectUris: (. + [$c] | unique)}}' <<<"$uris")"
    echo "Registered $callback with the gate."
  done
  echo "Could not keep $callback registered with the gate." >&2
  return 1
}

# A token that passes the gate, for the build's own checks. The workbench's session
# travels in X-Workbench-Session, so Authorization is free for it.
gate_token() {
  az account get-access-token --resource "api://$GATE_CLIENT_ID" --query accessToken -o tsv
}

# check <base URL> [gate token]: the API answers through nginx with its database and
# document storage, and a demo account signs in.
check() {
  local base="$1" auth=() health="" status
  if [ -n "${2:-}" ]; then auth=(-H "Authorization: Bearer $2"); fi
  for _ in $(seq 1 36); do
    health=$(curl -fsS -m 20 "${auth[@]}" "$base/api/health" 2>/dev/null || true)
    if [ -n "$health" ] && [ "$(jq -r '.database + "/" + .storage' <<<"$health" 2>/dev/null)" = "ok/ok" ]; then
      break
    fi
    sleep 10
  done
  if [ "$(jq -r '.database + "/" + .storage' <<<"${health:-"{}"}" 2>/dev/null)" != "ok/ok" ]; then
    echo "$base didn't answer with a working database and storage within 6 minutes." >&2
    echo "Last answer: ${health:-none}" >&2
    az containerapp logs show -n "$APP" -g "$RG" --container api --tail 50 --format text >&2 || true
    return 1
  fi
  MODEL=$(jq -r '.model' <<<"$health")
  status=$(curl -sS -m 20 -o /dev/null -w '%{http_code}' "${auth[@]}" -X POST "$base/api/auth/dev-login" \
    -H 'content-type: application/json' -d '{"email":"dexter.lindgren@quillfeather.example"}')
  if [ "$status" != "200" ]; then
    echo "The demo account couldn't sign in at $base (HTTP $status)." >&2
    return 1
  fi
  echo "$base answers, its database and storage work, and a demo account signs in."
}

# refused <base URL>: a request without a gate session gets no further than the gate,
# on the web app and on the API.
refused() {
  local path status
  for path in / /api/health /api/auth/dev-users; do
    # A gate just written takes a little while to apply.
    for _ in $(seq 1 12); do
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

revision_url() {
  echo "https://$(az containerapp revision show -n "$APP" -g "$RG" --revision "$1" \
    --query properties.fqdn -o tsv --only-show-errors)"
}

# Ingress changes after the app exists touch nothing else (no new version).
wait_ready() {
  local state=""
  for _ in $(seq 1 60); do
    state=$(az rest --method get --uri "$APP_URI?$API_VERSION" --query properties.provisioningState -o tsv)
    case "$state" in Succeeded) return 0 ;; Failed | Canceled) return 1 ;; esac
    sleep 5
  done
  return 1
}
restrict() {
  az containerapp ingress access-restriction set -n "$APP" -g "$RG" --rule-name runner-only \
    --ip-address "$RUNNER_IP/32" --action Allow --description "Only the build checking this version" \
    --only-show-errors >/dev/null && wait_ready
}
lift() {
  az containerapp ingress access-restriction remove -n "$APP" -g "$RG" --rule-name runner-only \
    --only-show-errors >/dev/null && wait_ready
}
send_traffic_to() {
  az containerapp ingress traffic set -n "$APP" -g "$RG" --revision-weight "$1=100" \
    --only-show-errors >/dev/null && wait_ready
}

# Until a link is confirmed, a failure (or a cancelled build) puts it back: a new app is
# deleted; an updated one goes back to the version that was running, and is opened again
# only if the gate refuses a request without a session; otherwise it stays closed.
DONE=false
rollback() {
  if [ "$DONE" = true ] || [ "$TWIN" = true ]; then return 0; fi
  if [ "$FIRST" = true ]; then
    echo "Deleting $APP: it did not pass its checks." >&2
    az containerapp delete -n "$APP" -g "$RG" --yes --only-show-errors || true
    return 0
  fi
  echo "The new version did not pass its checks; going back to $RUNNING." >&2
  restrict || true
  send_traffic_to "$RUNNING" || true
  az containerapp revision deactivate -n "$APP" -g "$RG" --revision "$NEW" --only-show-errors >/dev/null 2>&1 || true
  if lift && refused "$URL"; then
    echo "$RUNNING keeps running behind the gate." >&2
  else
    restrict || true
    echo "$APP is left reachable only from this build's address; run the build again." >&2
  fi
}
# shellcheck disable=SC2154  # code is set inside the trap
trap 'code=$?; rollback; rm -rf "$WORK"; exit $code' EXIT

if [ "$TWIN" = true ]; then
  step "Deploying the test twin $APP (only the runner may reach it; no gate, no model key)"
  write_spec true latest
  put_app
  check "$URL"
elif [ "$FIRST" = true ]; then
  step "Creating $APP, reachable only from the runner"
  write_spec true latest
  put_app
  check "$URL"
  step "Applying the gate"
  register_return_address
  put_gate
  refused "$URL"
  check "$URL" "$(gate_token)"
  step "Lifting the address restriction"
  lift
  refused "$URL"
  check "$URL" "$(gate_token)"
  DONE=true
else
  step "Updating $APP: the new version $SUFFIX beside $RUNNING, only the runner may reach either"
  write_spec true "$RUNNING"
  put_app
  register_return_address
  put_gate
  NEW_URL=$(revision_url "$NEW")
  refused "$NEW_URL"
  check "$NEW_URL" "$(gate_token)"
  step "Moving the traffic to $SUFFIX, then lifting the address restriction"
  send_traffic_to "$NEW"
  refused "$URL"
  check "$URL" "$(gate_token)"
  lift
  refused "$URL"
  DONE=true
  # Earlier versions stop; the new one has all the traffic.
  for old in $(az containerapp revision list -n "$APP" -g "$RG" --query "[?properties.active && name != '$NEW'].name" -o tsv); do
    az containerapp revision deactivate -n "$APP" -g "$RG" --revision "$old" --only-show-errors >/dev/null || true
  done
fi
echo "Review link for $LINK: $URL"

# The continuous inbox: a scheduled job checks the central mailbox every two minutes,
# even while the app sleeps, takes in what has arrived and reads it. Made after the
# app has started, so the database is migrated before the first check.
JOB="uw-workbench-${LINK}-mailbox"
JOB_URI="https://management.azure.com/subscriptions/$SUBSCRIPTION_ID/resourceGroups/$RG/providers/Microsoft.App/jobs/$JOB?$API_VERSION"
if [ -n "$MAILBOX" ]; then
  step "Mailbox check every 2 minutes: $MAILBOX"
  jq -n \
    --arg location "$LOCATION" --arg envId "$ENV_ID" --arg identity "$IDENTITY_ID" \
    --arg identityClientId "$IDENTITY_CLIENT_ID" --arg registry "$REGISTRY" \
    --arg apiImage "$API_IMAGE" --arg databaseUrl "$DATABASE_URL" \
    --arg anthropicKey "$ANTHROPIC_API_KEY" --arg graphSecret "$GRAPH_SECRET" \
    --arg storageUrl "$STORAGE_URL" --arg documents "$DOCUMENTS" --arg mailbox "$MAILBOX" \
    --arg tenant "$GRAPH_TENANT_ID" --arg client "$GRAPH_CLIENT_ID" '
  {
    location: $location,
    identity: { type: "UserAssigned", userAssignedIdentities: { ($identity): {} } },
    properties: {
      environmentId: $envId,
      configuration: {
        triggerType: "Schedule",
        scheduleTriggerConfig: { cronExpression: "*/2 * * * *", parallelism: 1, replicaCompletionCount: 1 },
        # A check that reads many new emails can take a while; the next one waits for it.
        replicaTimeout: 1800,
        replicaRetryLimit: 0,
        registries: [ { server: $registry, identity: $identity } ],
        secrets: ([
          { name: "database-url", value: $databaseUrl },
          { name: "graph-client-secret", value: $graphSecret }
        ] + (if $anthropicKey == "" then [] else [ { name: "anthropic-api-key", value: $anthropicKey } ] end))
      },
      template: {
        containers: [ {
          name: "check", image: $apiImage,
          command: [ "python", "-m", "app.intake.poll" ],
          resources: { cpu: 0.5, memory: "1Gi" },
          env: ([
            { name: "DATABASE_URL", secretRef: "database-url" },
            { name: "AZURE_STORAGE_ACCOUNT_URL", value: $storageUrl },
            { name: "AZURE_STORAGE_CONTAINER", value: $documents },
            { name: "AZURE_CLIENT_ID", value: $identityClientId },
            { name: "MODEL_MODE", value: "live" },
            { name: "INTAKE_MAILBOX", value: $mailbox },
            { name: "GRAPH_TENANT_ID", value: $tenant },
            { name: "GRAPH_CLIENT_ID", value: $client },
            { name: "GRAPH_CLIENT_SECRET", secretRef: "graph-client-secret" }
          ] + (if $anthropicKey == "" then [] else [ { name: "ANTHROPIC_API_KEY", secretRef: "anthropic-api-key" } ] end))
        } ]
      }
    }
  }' >"$WORK/job.json"
  az rest --method put --uri "$JOB_URI" --body "@$WORK/job.json" \
    --headers "Content-Type=application/json" --only-show-errors >/dev/null
  echo "Checking $MAILBOX every 2 minutes."
elif az rest --method get --uri "$JOB_URI" >/dev/null 2>&1; then
  # This link no longer watches the mailbox (another link does, or it was removed).
  az rest --method delete --uri "$JOB_URI" --only-show-errors >/dev/null
  echo "Stopped checking the mailbox from $APP."
fi
if [ -n "${GITHUB_OUTPUT:-}" ]; then echo "url=$URL" >>"$GITHUB_OUTPUT"; fi
if [ -n "${GITHUB_STEP_SUMMARY:-}" ] && [ "$TWIN" = false ]; then
  if [ "${MODEL:-}" = "configured" ]; then
    READING="Reads broker emails and documents with Claude."
    if [ "$SAMPLE_INBOX" = true ]; then
      READING="$READING The sample emails are read on its first start, which takes several minutes; refresh the Intake page to watch."
    fi
  else
    READING="This link has no model key, so uploaded emails are stored and wait for a person."
  fi
  {
    echo "### Review link: $LINK"
    echo
    echo "$URL"
    echo
    echo "Built from commit \`$SHA\`. Sign in with your Microsoft account at the gate, then pick any of the synthetic demo users (no password); the README lists what each role can do. It sleeps when unused and wakes on the next visit, which takes up to a minute."
    echo
    echo "$READING"
    if [ -n "$MAILBOX" ]; then
      echo
      echo "Watches **$MAILBOX**: email sent or forwarded there shows up on the Intake page within about 2 minutes."
    fi
  } >>"$GITHUB_STEP_SUMMARY"
fi
