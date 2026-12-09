#!/usr/bin/env bash
# Underwriting workbench: has every review link that is not a test copy email each
# suggestion sent from its Suggest panel, as written and with its screenshots, to the one
# inbox the owner names. Run once, after setup-review-links.sh, signed in to Azure and
# GitHub, from a checkout:
#
#   infra/azure/setup-suggestion-mail.sh
#
# or in Azure Cloud Shell (Bash) at https://shell.azure.com:
#
#   gh api -H "Accept: application/vnd.github.raw" "repos/kai622-byte/UW-Workbench/contents/infra/azure/setup-suggestion-mail.sh?ref=main" > setup-suggestion-mail.sh
#   bash setup-suggestion-mail.sh
#
# It asks for the inbox's address, the mail server (SMTP on a port that takes STARTTLS),
# the sender's user name and From address, and the sender's password, hidden as you type.
# Before storing anything it sends one test message to the inbox with exactly those
# values, verifying the server's certificate, and stops with the server's answer if that
# fails. Then it saves the inbox, the user name, the From address and the password in the
# review links' Key Vault, and the server's host and port as GitHub repository variables.
# The next build of each link passes them to its API; a test twin never gets them.
#
# The inbox's address is asked for every time and is written in no file and no repository
# variable: it lives in Key Vault alone, and the build masks it. An app password can read
# the whole mailbox it belongs to, so a sender account kept only for this is safest.
#
# Safe to run again: it replaces the four secrets and the two variables.
set -euo pipefail

REPO="${REPO:-kai622-byte/UW-Workbench}"

step() { printf '\n== %s\n' "$*"; }
ask() {
  local prompt="$1" default="${2:-}" answer
  if [ -n "$default" ]; then prompt="$prompt [$default]"; fi
  read -r -p "$prompt: " answer </dev/tty
  echo "${answer:-$default}"
}
# Addresses are compared without regard to case. The Mac's bash 3.2 has no ${var,,}.
lower() { printf '%s' "$1" | tr '[:upper:]' '[:lower:]'; }

step "Checking you're signed in to Azure and to GitHub"
if ! gh auth status >/dev/null 2>&1; then
  echo "Sign in to GitHub first:  gh auth login --hostname github.com --git-protocol https --web"
  exit 1
fi
if ! az account show >/dev/null 2>&1; then
  echo "Sign in to Azure first:  az login"
  exit 1
fi
KV=$(gh variable get AZURE_KEY_VAULT --repo "$REPO" 2>/dev/null || true)
if [ -z "$KV" ]; then
  echo "Run setup-review-links.sh first: its Key Vault holds the mail secrets." >&2
  exit 1
fi
echo "Azure subscription: $(az account show --query name -o tsv); Key Vault: $KV"

step "Where suggestions go, and who sends them"
INBOX=$(ask "The inbox suggestions are emailed to")
if [ -z "$INBOX" ]; then echo "An inbox is needed." >&2; exit 1; fi
HOST=$(ask "The mail server (SMTP)" \
  "$(gh variable get SUGGESTION_SMTP_HOST --repo "$REPO" 2>/dev/null || echo smtp.gmail.com)")
PORT=$(ask "Its port, which takes STARTTLS" \
  "$(gh variable get SUGGESTION_SMTP_PORT --repo "$REPO" 2>/dev/null || echo 587)")
if [ -z "$HOST" ]; then echo "A mail server is needed." >&2; exit 1; fi
if ! [[ "$PORT" =~ ^[0-9]+$ ]]; then echo "The port is a number, such as 587." >&2; exit 1; fi
USERNAME=$(ask "The sender's user name on that server (for Google, the account's address)")
if [ -z "$USERNAME" ]; then echo "A user name is needed." >&2; exit 1; fi
FROM=$(ask "The From address" "$USERNAME")
read -r -s -p "The sender's password (for Google, an app password; hidden as you type): " PASSWORD </dev/tty
echo
if [ -z "$PASSWORD" ]; then echo "A password is needed." >&2; exit 1; fi

if [ "$(lower "$USERNAME")" = "$(lower "$INBOX")" ] || [ "$(lower "$FROM")" = "$(lower "$INBOX")" ]; then
  cat >&2 <<'WARN'

The sender is the inbox itself. Its password can then read that whole mailbox, not only
the suggestions, and it will be held in Key Vault and given to the API of every review
link that is not a test copy. A separate account kept only for sending is safer.
WARN
  read -r -p "Go on with the inbox as the sender? [y/N]: " GO_ON </dev/tty
  if [[ ! "$GO_ON" =~ ^[Yy] ]]; then
    echo "Nothing was sent or stored." >&2
    exit 1
  fi
fi

# One message to the inbox with exactly the values about to be stored, so that nothing is
# stored that cannot send. The values reach Python through its environment, never as
# arguments, which other programs on the machine could list. starttls() given no context
# does not verify the server's certificate, so it is given one that does.
send_test() {
  SMTP_HOST="$HOST" SMTP_PORT="$PORT" SMTP_USERNAME="$USERNAME" SMTP_PASSWORD="$PASSWORD" \
    MAIL_FROM="$FROM" MAIL_TO="$INBOX" python3 - <<'PY'
import os
import smtplib
import ssl
import sys
from email.message import EmailMessage
from email.utils import formatdate


def text(reply):
    return reply.decode(errors="replace") if isinstance(reply, bytes) else str(reply)


message = EmailMessage()
message["Subject"] = "Underwriting workbench: suggestion mail test"
message["From"] = os.environ["MAIL_FROM"]
message["To"] = os.environ["MAIL_TO"]
message["Date"] = formatdate(usegmt=True)
message.set_content(
    "This is the test message from setup-suggestion-mail.sh, sent with the settings it"
    " is about to store.\n\n"
    "Suggestions from the workbench's review links will come from this sender. If this"
    " message was filed as spam, mark it as not spam and add a filter for the sender.\n"
)
server = smtplib.SMTP(timeout=20)
try:
    server.connect(os.environ["SMTP_HOST"], int(os.environ["SMTP_PORT"]))
    server.starttls(context=ssl.create_default_context())
    server.login(os.environ["SMTP_USERNAME"], os.environ["SMTP_PASSWORD"])
    server.send_message(message)
except smtplib.SMTPResponseException as error:
    sys.exit(f"The mail server answered {error.smtp_code}: {text(error.smtp_error)}")
except smtplib.SMTPRecipientsRefused as error:
    replies = "; ".join(f"{code} {text(reply)}" for code, reply in error.recipients.values())
    sys.exit(f"The mail server refused the inbox: {replies}")
except (smtplib.SMTPException, OSError) as error:
    sys.exit(f"The test message could not be sent: {error}")
else:
    try:
        server.quit()
    except (smtplib.SMTPException, OSError):
        pass
finally:
    server.close()
PY
}

step "Sending a test message to the inbox"
if ! send_test; then
  cat >&2 <<'FAILED'
Nothing was stored. Check the values and run this again. A Google account needs
2-Step Verification on and an app password, not its own password.
FAILED
  exit 1
fi
echo "The mail server accepted the test message."

step "Saving the inbox, the sender and its password in Key Vault"
az keyvault secret set --vault-name "$KV" -n suggestion-inbox --value "$INBOX" -o none --only-show-errors
az keyvault secret set --vault-name "$KV" -n suggestion-smtp-username --value "$USERNAME" -o none --only-show-errors
az keyvault secret set --vault-name "$KV" -n suggestion-mail-from --value "$FROM" -o none --only-show-errors
az keyvault secret set --vault-name "$KV" -n suggestion-smtp-password --value "$PASSWORD" -o none --only-show-errors
unset PASSWORD

# The host last: a link's build reads the secrets only when the host is set, so a run cut
# short before this leaves every link as it was.
step "Saving the mail server as GitHub repository variables"
set_var() { gh variable set "$1" --repo "$REPO" --body "$2" >/dev/null; }
set_var SUGGESTION_SMTP_PORT "$PORT"
set_var SUGGESTION_SMTP_HOST "$HOST"

cat <<DONE

Done. Every review link that is not a test copy emails its suggestions from its next
build (a push to main, or run the "Review link" workflow by hand on a link's branch); its
build summary then says "Suggestions on this link are emailed."

Look for the test message in the inbox now, and in spam: if it was filed there, mark it as
not spam and add a filter for the sender. Run this script again to change any of it.
DONE
