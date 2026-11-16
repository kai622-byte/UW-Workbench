#!/usr/bin/env bash
# Underwriting workbench: connects one review link to a central submissions mailbox
# ("Continuous inbox" in docs/plan.md). Run once, after setup-review-links.sh, in Azure
# Cloud Shell (Bash) at https://shell.azure.com:
#
#   gh api -H "Accept: application/vnd.github.raw" "repos/kai622-byte/UW-Workbench/contents/infra/azure/setup-mailbox.sh?ref=m1-intake-extraction" > setup-mailbox.sh
#   bash setup-mailbox.sh
#
# In your Microsoft 365 developer tenant (it asks you to sign in to it as its admin,
# twice: once for Microsoft Entra, once for Exchange) it:
#   - creates a shared mailbox, e.g. submissions@<your tenant>.onmicrosoft.com
#     (shared mailboxes need no licence);
#   - registers an app, "UW Workbench intake mailbox", with a client secret that
#     expires in 6 months;
#   - lets that app read and move mail in that one mailbox and nowhere else (an
#     Exchange role assignment limited to the mailbox; the app gets no tenant-wide
#     Microsoft Graph permission).
# Then, back in your Azure subscription, it saves the secret in the review links' Key
# Vault and the names as GitHub repository variables. The next push publishes a
# scheduled check of the mailbox every 2 minutes from the chosen milestone's link.
#
# Safe to run again: it reuses what exists and replaces the secret, which renews it.
# Use synthetic emails only: never send or forward real broker mail to this mailbox.
set -euo pipefail

REPO="${REPO:-kai622-byte/UW-Workbench}"
APP_NAME="UW Workbench intake mailbox"
SCOPE_NAME="uw-workbench intake mailbox"

step() { printf '\n== %s\n' "$*"; }
ask() {
  local prompt="$1" default="$2" answer
  read -r -p "$prompt [$default]: " answer </dev/tty
  echo "${answer:-$default}"
}

step "Checking you're signed in to Azure and to GitHub"
if ! gh auth status >/dev/null 2>&1; then
  echo "Sign in to GitHub first:  gh auth login --hostname github.com --git-protocol https --web"
  exit 1
fi
AZURE_SUBSCRIPTION=$(az account show --query id -o tsv)
KV=$(gh variable get AZURE_KEY_VAULT --repo "$REPO" 2>/dev/null || true)
if [ -z "$KV" ]; then
  echo "Run setup-review-links.sh first: its Key Vault holds the mailbox secret." >&2
  exit 1
fi
echo "Azure subscription: $(az account show --query name -o tsv); Key Vault: $KV"

step "Which tenant and mailbox"
DEV_TENANT=$(ask "Your Microsoft 365 developer tenant's domain (e.g. contoso.onmicrosoft.com)" \
  "$(gh variable get GRAPH_TENANT_DOMAIN --repo "$REPO" 2>/dev/null || echo "")")
if [ -z "$DEV_TENANT" ]; then echo "A tenant domain is needed." >&2; exit 1; fi
ADDRESS=$(ask "The submissions mailbox address" \
  "$(gh variable get INTAKE_MAILBOX --repo "$REPO" 2>/dev/null || echo "submissions@$DEV_TENANT")")
MILESTONE=$(ask "Which milestone's review link should watch it" \
  "$(gh variable get INTAKE_MAILBOX_MILESTONE --repo "$REPO" 2>/dev/null || echo m1)")
if ! [[ "$MILESTONE" =~ ^m[0-9]+[a-z]?$ ]]; then
  echo "Milestone must look like m1 or m1b." >&2
  exit 1
fi

step "Signing in to $DEV_TENANT as its admin (Microsoft Entra)"
az login --tenant "$DEV_TENANT" --allow-no-subscriptions --use-device-code --only-show-errors >/dev/null
DEV_TENANT_ID=$(az account show --query tenantId -o tsv)

step "App registration \"$APP_NAME\""
APP_ID=$(az ad app list --display-name "$APP_NAME" --query "[0].appId" -o tsv)
if [ -z "$APP_ID" ]; then
  APP_ID=$(az ad app create --display-name "$APP_NAME" --sign-in-audience AzureADMyOrg \
    --query appId -o tsv)
fi
SP_ID=$(az ad sp show --id "$APP_ID" --query id -o tsv 2>/dev/null || true)
if [ -z "$SP_ID" ]; then
  SP_ID=$(az ad sp create --id "$APP_ID" --query id -o tsv)
fi
# A new secret replaces the old one, so rerunning this renews it.
SECRET=$(az ad app credential reset --id "$APP_ID" --display-name "review links" \
  --end-date "$(date -u -d '+6 months' +%Y-%m-%d)" --query password -o tsv --only-show-errors)
echo "App $APP_ID, secret renewed until $(date -u -d '+6 months' +%Y-%m-%d)."

step "Mailbox $ADDRESS and the app's access to it (Exchange; sign in again when asked)"
pwsh -NoProfile -NonInteractive -Command - <<PWSH
\$ErrorActionPreference = 'Stop'
Import-Module ExchangeOnlineManagement
Connect-ExchangeOnline -Device -Organization '$DEV_TENANT' -ShowBanner:\$false
if (-not (Get-EXOMailbox -Identity '$ADDRESS' -ErrorAction SilentlyContinue)) {
  New-Mailbox -Shared -Name 'Submissions' -DisplayName 'Submissions' -PrimarySmtpAddress '$ADDRESS' | Out-Null
  Write-Host 'Created the shared mailbox.'
}
if (-not (Get-ServicePrincipal -Identity '$SP_ID' -ErrorAction SilentlyContinue)) {
  New-ServicePrincipal -AppId '$APP_ID' -ObjectId '$SP_ID' -DisplayName '$APP_NAME' | Out-Null
}
if (-not (Get-ManagementScope -Identity '$SCOPE_NAME' -ErrorAction SilentlyContinue)) {
  New-ManagementScope -Name '$SCOPE_NAME' -RecipientRestrictionFilter "PrimarySmtpAddress -eq '$ADDRESS'" | Out-Null
}
try {
  New-ManagementRoleAssignment -App '$SP_ID' -Role 'Application Mail.ReadWrite' -CustomResourceScope '$SCOPE_NAME' | Out-Null
  Write-Host 'Gave the app read and move access to this mailbox only.'
} catch {
  if ("\$_" -notmatch 'already') { throw }
}
Test-ServicePrincipalAuthorization -Identity '$SP_ID' -Resource '$ADDRESS' | Format-Table RoleName, InScope -AutoSize
Disconnect-ExchangeOnline -Confirm:\$false
PWSH

step "Back to your Azure subscription: saving the secret in Key Vault"
az account set --subscription "$AZURE_SUBSCRIPTION"
az keyvault secret set --vault-name "$KV" -n graph-client-secret --value "$SECRET" \
  --expires "$(date -u -d '+6 months' +%Y-%m-%dT%H:%M:%SZ)" --only-show-errors >/dev/null
unset SECRET

step "Saving the names as GitHub repository variables"
set_var() { gh variable set "$1" --repo "$REPO" --body "$2" >/dev/null; }
set_var GRAPH_TENANT_DOMAIN "$DEV_TENANT"
set_var GRAPH_TENANT_ID "$DEV_TENANT_ID"
set_var GRAPH_CLIENT_ID "$APP_ID"
set_var INTAKE_MAILBOX "$ADDRESS"
set_var INTAKE_MAILBOX_MILESTONE "$MILESTONE"

cat <<DONE

Done. The ${MILESTONE} review link will check $ADDRESS every 2 minutes from its next
publish (push to its branch, or run the "Review link" workflow by hand).

Send or forward synthetic broker emails to $ADDRESS; they show up on the Intake page
within about 2 minutes, and move to a "Taken in" folder in the mailbox. The secret
expires on $(date -u -d '+6 months' +%Y-%m-%d); run this script again before then.
DONE
