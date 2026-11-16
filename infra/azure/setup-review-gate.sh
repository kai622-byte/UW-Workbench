#!/usr/bin/env bash
# Underwriting workbench: one-time setup of the gate in front of every review link
# (plan section 11, Step 1, "The gate"). Run after setup-review-links.sh, signed in to
# Azure and GitHub as the directory's owner:
#
#   GATE_USERS="you@example.com" infra/azure/setup-review-gate.sh
#
# GATE_USERS names the Microsoft accounts that may open a link (sign-in names or
# email addresses of people in this directory, comma- or space-separated). Running it
# again with a different list replaces the list; the next push to a link applies it.
#
# It creates or updates, in this subscription's directory:
#   - an app registration, "uw-workbench-review-gate", that Azure's sign-in layer on
#     each link signs people in with. Only people assigned to it can get a token for
#     it, and the links accept only the people named here;
#   - its client secret, in Key Vault as gate-client-secret;
#   - an app role, Review.Check, given to the GitHub Actions sign-in so a build can
#     check a link through the gate (a token in Authorization; the workbench's own
#     session travels in X-Workbench-Session);
#   - GitHub Actions as an owner of that app registration, with the directory
#     permission to change only applications it owns (Application.ReadWrite.OwnedBy),
#     so a build can add and remove each link's sign-in return address;
# and saves GATE_CLIENT_ID and GATE_ALLOWED_OBJECT_IDS as GitHub repository variables.
# Safe to run again.
set -euo pipefail

REPO="${REPO:-kai622-byte/UW-Workbench}"
GATE_APP="uw-workbench-review-gate"
GH_APP="uw-workbench-review-github-actions"
GRAPH_APP_ID="00000003-0000-0000-c000-000000000000"
OWNED_BY_ROLE="18a4783c-866b-4cc7-a460-3d5e5662c884" # Application.ReadWrite.OwnedBy
: "${GATE_USERS:?Name the Microsoft accounts that may open a review link: GATE_USERS=\"you@example.com\"}"

step() { printf '\n== %s\n' "$*"; }
graph() { az rest --only-show-errors --headers "Content-Type=application/json" "$@"; }

KV=$(gh variable get AZURE_KEY_VAULT --repo "$REPO")
TENANT_ID=$(az account show --query tenantId -o tsv)

step "App registration $GATE_APP"
GATE_ID=$(az ad app list --display-name "$GATE_APP" --query "[0].appId" -o tsv)
if [ -z "$GATE_ID" ]; then
  GATE_ID=$(az ad app create --display-name "$GATE_APP" --sign-in-audience AzureADMyOrg \
    --enable-id-token-issuance true --query appId -o tsv)
fi
GATE_OBJECT=$(az ad app show --id "$GATE_ID" --query id -o tsv)
# Tokens for the gate name it as api://<id>, in the current (v2) format, and it has one
# role, for builds checking a link.
ROLE_ID=$(az ad app show --id "$GATE_ID" --query "appRoles[?value=='Review.Check'].id | [0]" -o tsv)
ROLE_ID="${ROLE_ID:-$(uuidgen | tr '[:upper:]' '[:lower:]')}"
graph --method patch --uri "https://graph.microsoft.com/v1.0/applications/$GATE_OBJECT" --body "{
  \"identifierUris\": [\"api://$GATE_ID\"],
  \"api\": {\"requestedAccessTokenVersion\": 2},
  \"web\": {\"implicitGrantSettings\": {\"enableIdTokenIssuance\": true}},
  \"appRoles\": [{
    \"id\": \"$ROLE_ID\", \"value\": \"Review.Check\", \"isEnabled\": true,
    \"allowedMemberTypes\": [\"Application\"],
    \"displayName\": \"Check a review link\",
    \"description\": \"Lets the review-link build check a link through its gate.\"
  }]
}"
if ! az ad sp show --id "$GATE_ID" >/dev/null 2>&1; then
  az ad sp create --id "$GATE_ID" >/dev/null
fi
GATE_SP=$(az ad sp show --id "$GATE_ID" --query id -o tsv)
# Only people (and the build) assigned to it can sign in to it at all.
graph --method patch --uri "https://graph.microsoft.com/v1.0/servicePrincipals/$GATE_SP" \
  --body '{"appRoleAssignmentRequired": true}'

assigned() {
  graph --method get --uri "https://graph.microsoft.com/v1.0/servicePrincipals/$GATE_SP/appRoleAssignedTo" \
    --query "value[?principalId=='$1'] | length(@)" -o tsv
}

step "People who may open a link"
ALLOWED=()
for name in ${GATE_USERS//,/ }; do
  # A personal Microsoft account is in the directory as name_domain#EXT#@…, with the
  # address it signs in with among its other emails.
  user=$(graph --method get --uri "https://graph.microsoft.com/v1.0/users?\$filter=userPrincipalName%20eq%20'$name'%20or%20mail%20eq%20'$name'%20or%20otherMails/any(m:m%20eq%20'$name')&\$select=id" --query "value[0].id" -o tsv)
  if [ -z "$user" ]; then
    prefix="${name//@/_}#EXT#"
    user=$(az ad user list --query "[?starts_with(userPrincipalName, '$prefix')].id | [0]" -o tsv)
  fi
  if [ -z "$user" ]; then
    echo "No one in this directory signs in as $name." >&2
    exit 1
  fi
  if [ "$(assigned "$user")" = "0" ]; then
    graph --method post --uri "https://graph.microsoft.com/v1.0/servicePrincipals/$GATE_SP/appRoleAssignedTo" \
      --body "{\"principalId\": \"$user\", \"resourceId\": \"$GATE_SP\", \"appRoleId\": \"00000000-0000-0000-0000-000000000000\"}" >/dev/null
  fi
  echo "$name ($user)"
  ALLOWED+=("$user")
done
# People assigned earlier but no longer named lose the assignment.
graph --method get --uri "https://graph.microsoft.com/v1.0/servicePrincipals/$GATE_SP/appRoleAssignedTo" \
  --query "value[?principalType=='User'].[id, principalId]" -o tsv |
  while read -r assignment principal; do
    if [[ " ${ALLOWED[*]} " != *" $principal "* ]]; then
      graph --method delete --uri "https://graph.microsoft.com/v1.0/servicePrincipals/$GATE_SP/appRoleAssignedTo/$assignment"
      echo "Removed $principal"
    fi
  done

step "The build may check links through the gate and register their return addresses"
GH_ID=$(az ad app list --display-name "$GH_APP" --query "[0].appId" -o tsv)
GH_SP=$(az ad sp show --id "$GH_ID" --query id -o tsv)
if [ "$(assigned "$GH_SP")" = "0" ]; then
  graph --method post --uri "https://graph.microsoft.com/v1.0/servicePrincipals/$GATE_SP/appRoleAssignedTo" \
    --body "{\"principalId\": \"$GH_SP\", \"resourceId\": \"$GATE_SP\", \"appRoleId\": \"$ROLE_ID\"}" >/dev/null
fi
if [ "$(az ad app owner list --id "$GATE_ID" --query "[?id=='$GH_SP'] | length(@)" -o tsv)" = "0" ]; then
  az ad app owner add --id "$GATE_ID" --owner-object-id "$GH_SP"
fi
GRAPH_SP=$(az ad sp show --id "$GRAPH_APP_ID" --query id -o tsv)
if [ "$(graph --method get --uri "https://graph.microsoft.com/v1.0/servicePrincipals/$GH_SP/appRoleAssignments" \
  --query "value[?appRoleId=='$OWNED_BY_ROLE'] | length(@)" -o tsv)" = "0" ]; then
  graph --method post --uri "https://graph.microsoft.com/v1.0/servicePrincipals/$GH_SP/appRoleAssignments" \
    --body "{\"principalId\": \"$GH_SP\", \"resourceId\": \"$GRAPH_SP\", \"appRoleId\": \"$OWNED_BY_ROLE\"}" >/dev/null
fi

step "Client secret (Key Vault $KV, gate-client-secret)"
if ! az keyvault secret show --vault-name "$KV" -n gate-client-secret >/dev/null 2>&1 ||
  [ "${ROTATE_SECRET:-}" = "1" ]; then
  SECRET=$(az ad app credential reset --id "$GATE_ID" --append --display-name review-links \
    --years 1 --query password -o tsv --only-show-errors)
  az keyvault secret set --vault-name "$KV" -n gate-client-secret --value "$SECRET" -o none
  echo "Saved. It expires in a year: run again with ROTATE_SECRET=1 before then."
else
  echo "Already saved. ROTATE_SECRET=1 makes a new one."
fi

step "Saving the names in GitHub (repository variables; none of them is a secret)"
# The links accept the people named, and the build (to check them through the gate).
gh variable set GATE_CLIENT_ID --repo "$REPO" --body "$GATE_ID" >/dev/null
gh variable set GATE_ALLOWED_OBJECT_IDS --repo "$REPO" \
  --body "$(IFS=,; echo "${ALLOWED[*]},$GH_SP")" >/dev/null
echo "Tenant $TENANT_ID, gate $GATE_ID. Push to a link's branch to apply it."
