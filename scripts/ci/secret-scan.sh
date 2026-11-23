#!/usr/bin/env bash
# The secret scan (docs/review-pack/supply-chain.md), the same in CI and on a laptop.
#
#   bash scripts/ci/secret-scan.sh              the history reachable from HEAD (every push and PR)
#   bash scripts/ci/secret-scan.sh --all        every branch and tag (the run started by hand)
#   bash scripts/ci/secret-scan.sh --self-test  only the test of the scan itself
#
# gitleaks comes from $GITLEAKS, else the PATH; CI fetches the release by exact version and
# checks its SHA-256 (.github/workflows/ci.yml). jq reads its report. The configuration is
# .gitleaks.toml at the repository root.
#
# It never prints a secret. gitleaks runs with --redact and quietly (no --verbose), so it
# prints no finding itself; its report goes to a temporary folder that is removed on exit and
# is never uploaded; this script prints its own line per finding with the rule, the file, the
# line and the short commit, and nothing of the match, the author or the message. Every run
# first proves it: it commits a key made up at that moment to a throwaway repository, scans
# it the same way, and fails if the key is not found or if its value appears in anything the
# scan wrote. Do not add `set -x` or --verbose here.
set -euo pipefail

usage() {
  sed -n '2,6p' "$0" | sed 's/^# \{0,1\}//'
}

mode=head
case "${1:-}" in
  "") ;;
  --all) mode=all ;;
  --self-test) mode=self-test ;;
  -h | --help)
    usage
    exit 0
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac

gitleaks=${GITLEAKS:-gitleaks}
if ! command -v "$gitleaks" >/dev/null 2>&1; then
  echo "secret-scan: gitleaks not found (set GITLEAKS or put it on the PATH)" >&2
  exit 2
fi
if ! command -v jq >/dev/null 2>&1; then
  echo "secret-scan: jq not found" >&2
  exit 2
fi

root=$(git rev-parse --show-toplevel)
config="$root/.gitleaks.toml"
work=$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/secret-scan.XXXXXX")
trap 'rm -rf "$work"' EXIT

# Message text for a GitHub annotation: %, CR and LF escaped as the runner expects.
escape() {
  local s=$1
  s=${s//\%/%25}
  s=${s//$'\r'/%0D}
  s=${s//$'\n'/%0A}
  printf '%s' "$s"
}

# run_gitleaks REPO LOG_OPTS REPORT LOG: scan REPO's history; gitleaks' own output goes to LOG.
run_gitleaks() {
  "$gitleaks" git --config "$config" --redact --no-banner --log-level warn \
    --report-format json --report-path "$3" --exit-code 0 "--log-opts=$2" "$1" >"$4" 2>&1
}

# print_findings REPORT: one line per finding, with nothing of the match.
print_findings() {
  jq -r '.[] | [.RuleID, .File, (.StartLine | tostring), .Commit[0:7]] | @tsv' "$1" |
    while IFS=$'\t' read -r rule file line commit; do
      text="rule $rule in $file, line $line, commit $commit"
      if [ "${GITHUB_ACTIONS:-}" = true ]; then
        echo "::error title=Secret scan::$(escape "$text")"
      else
        echo "secret-scan: $text"
      fi
    done
}

self_test() {
  local repo="$work/self-test" prefix secret key found
  # A key in the workbench's own format (api/app/ingestion/keys.py), made up now and kept
  # only in this shell's memory and the throwaway repository.
  prefix=$(od -An -N4 -tx1 /dev/urandom | tr -d ' \n')
  secret=$(head -c 32 /dev/urandom | base64 | tr '+/' '-_' | tr -d '=\n')
  key="wbk_${prefix}_${secret}"

  mkdir -p "$repo"
  git -c init.defaultBranch=main init -q "$repo"
  printf 'WORKBENCH_SENDER_KEY=%s\n' "$key" >"$repo/sender.env"
  git -C "$repo" add sender.env
  git -C "$repo" -c user.name=secret-scan -c user.email=secret-scan@scan.example \
    -c commit.gpgsign=false -c core.hooksPath=/dev/null commit -q -m "A key made up for the self-test"

  if ! run_gitleaks "$repo" HEAD "$work/self-test.json" "$work/self-test.log"; then
    echo "secret-scan: self-test failed: gitleaks could not scan the throwaway repository" >&2
    cat "$work/self-test.log" >&2
    return 1
  fi
  print_findings "$work/self-test.json" >"$work/self-test.printed"

  found=$(jq '[.[] | select(.RuleID == "workbench-sender-key" and .File == "sender.env")] | length' \
    "$work/self-test.json")
  if [ "$found" -lt 1 ]; then
    echo "secret-scan: self-test failed: a key committed to a throwaway repository was not found" >&2
    return 1
  fi
  # Neither the whole key nor its secret part may appear in what gitleaks printed, in the
  # lines this script prints, or in the report itself.
  local file
  for file in "$work/self-test.log" "$work/self-test.printed" "$work/self-test.json"; do
    if grep -F -q -e "$key" -e "$secret" "$file"; then
      echo "secret-scan: self-test failed: the made-up key appears in the scan's output ($(basename "$file"))" >&2
      return 1
    fi
  done
  echo "secret-scan: self-test passed: a key made up for this run was found (rule workbench-sender-key) and its value appears nowhere in the scan's output"
}

self_test
if [ "$mode" = self-test ]; then
  exit 0
fi

if [ "$(git -C "$root" rev-parse --is-shallow-repository)" = true ]; then
  echo "secret-scan: this clone is shallow, so its history cannot be scanned whole (CI: fetch-depth: 0)" >&2
  exit 2
fi

if [ "$mode" = all ]; then
  log_opts=--all
  what="every branch and tag"
else
  log_opts=HEAD
  what="the history reachable from HEAD"
fi
commits=$(git -C "$root" rev-list --count "$log_opts")
version=$("$gitleaks" version)

if ! run_gitleaks "$root" "$log_opts" "$work/report.json" "$work/report.log"; then
  echo "secret-scan: gitleaks could not complete the scan" >&2
  cat "$work/report.log" >&2
  exit 2
fi
# Warnings only (it runs at --log-level warn), for example a file it skipped.
cat "$work/report.log"

count=$(jq length "$work/report.json")
summary="Secret scan: $count finding(s) in $commits commits ($what), gitleaks $version"
if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
  echo "$summary" >>"$GITHUB_STEP_SUMMARY"
fi

if [ "$count" -gt 0 ]; then
  print_findings "$work/report.json"
  cat >&2 <<'EOF'
secret-scan: treat each finding as a leaked secret: replace it where it is issued first.
  History is rewritten only if the owner decides to. A match that is shown not to be a
  secret is allowed in .gitleaks.toml by a narrow rule, with the reason beside it.
EOF
  exit 1
fi
echo "secret-scan: no secrets found in $commits commits ($what), gitleaks $version"
