#!/usr/bin/env bash
# The secret scan (docs/review-pack/supply-chain.md), the same in CI and on a laptop.
#
#   bash scripts/ci/secret-scan.sh              the history reachable from HEAD (every push and PR)
#   bash scripts/ci/secret-scan.sh --all        every branch and tag (the run started by hand)
#   bash scripts/ci/secret-scan.sh --self-test  only the test of the scan itself
#
# Exit 0: nothing found. 1: something found. 2: the scan could not be trusted to be whole
# (gitleaks or git failed, the clone is shallow, a .gitleaksignore file is present, a tool is
# missing, or the self-test failed).
#
# gitleaks comes from $GITLEAKS, else the PATH; CI fetches the release by exact version and
# checks its SHA-256 (.github/workflows/ci.yml). jq reads its report. The configuration is
# .gitleaks.toml at the repository root, and nothing else may waive a finding: an inline
# `gitleaks:allow` comment is ignored and a .gitleaksignore file stops the scan. A merge commit
# is read as what its author changed while merging (git's --remerge-diff), so a secret added
# while resolving a merge is found, and nothing is reported twice.
#
# It never prints a secret. gitleaks runs with --redact and quietly (no --verbose), so it
# prints no finding itself; its report goes to a temporary folder that is removed on exit and
# is never uploaded; this script prints its own line per finding with the rule, the file, the
# line and the short commit, and nothing of the match, the author or the message. Every run
# first proves it on a throwaway repository holding secrets made up at that moment (see
# self_test). Do not add `set -x` or --verbose here.
set -euo pipefail

usage() {
  sed -n '2,6p' "$0" | sed 's/^# \{0,1\}//'
}

mode="head"
case "${1:-}" in
  "") ;;
  --all) mode="all" ;;
  --self-test) mode="self-test" ;;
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
# gitleaks reads a .gitleaksignore from --gitleaks-ignore-path; this one is empty. (It also
# reads one from the folder it scans, whatever the flag says: refuse_ignore_file stops that.)
no_ignore="$work/.gitleaksignore"
: >"$no_ignore"

# isolated COMMAND...: run COMMAND with none of the caller's git environment and no system or
# global git configuration, so a setting such as color.ui=always or a GIT_DIR cannot change
# what git shows gitleaks.
isolated() {
  env -u GIT_DIR -u GIT_WORK_TREE -u GIT_INDEX_FILE -u GIT_OBJECT_DIRECTORY \
    -u GIT_ALTERNATE_OBJECT_DIRECTORIES -u GIT_COMMON_DIR -u GIT_NAMESPACE \
    -u GIT_CEILING_DIRECTORIES -u GIT_CONFIG -u GIT_CONFIG_PARAMETERS -u GIT_CONFIG_COUNT \
    GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null "$@"
}

# Message text for a GitHub annotation: %, CR and LF escaped as the runner expects.
escape() {
  local s=$1
  s=${s//\%/%25}
  s=${s//$'\r'/%0D}
  s=${s//$'\n'/%0A}
  printf '%s' "$s"
}

# refuse_ignore_file DIR: fail if DIR holds a .gitleaksignore, which would waive findings
# outside .gitleaks.toml.
refuse_ignore_file() {
  if [ -e "$1/.gitleaksignore" ]; then
    echo "secret-scan: a .gitleaksignore file would waive findings; allow a match in .gitleaks.toml instead" >&2
    return 1
  fi
}

# run_gitleaks REPO LOG_OPTS REPORT LOG: scan REPO's history; gitleaks' own output goes to LOG.
# Fails if gitleaks fails or logs an error: when git fails partway, gitleaks logs git's error
# and still exits 0, having read only part of the history.
run_gitleaks() {
  refuse_ignore_file "$1" || return 1
  isolated "$gitleaks" git --config "$config" --redact --no-banner --no-color --log-level warn \
    --platform none --ignore-gitleaks-allow --gitleaks-ignore-path "$no_ignore" \
    --report-format json --report-path "$3" --exit-code 0 "--log-opts=$2" "$1" >"$4" 2>&1 ||
    return 1
  if grep -E -q '^[^ ]+ (ERR|FTL|PNC) ' "$4"; then
    return 1
  fi
}

# print_log LOG: what gitleaks said beyond its count of findings (a skipped file, say), if
# anything.
print_log() {
  grep -v -E '^[^ ]+ WRN leaks found: [0-9]+$' "$1" | sed 's/^/secret-scan: gitleaks: /' || true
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

# random_alnum N: N random letters and digits.
random_alnum() {
  head -c 96 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | cut -c "1-$1"
}

# random_generic_value: 64 characters for gitleaks' generic rule to find without fail. That
# rule drops a value holding any of about 1,450 common words, and a random letter-and-digit
# value holds one about one time in a hundred; from these 19 characters the only such words
# are "000000" and "xxxxxx". The rule also needs an entropy of 3.5, which 64 of them give.
random_generic_value() {
  head -c 4096 /dev/urandom | LC_ALL=C tr -dc '0-9zqjxvkfwy' | cut -c 1-64
}

# random_sender_key: a key in the workbench's own format (api/app/ingestion/keys.py, new_key).
random_sender_key() {
  printf 'wbk_%s_%s' "$(od -An -N4 -tx1 /dev/urandom | tr -d ' \n')" \
    "$(head -c 32 /dev/urandom | base64 | tr '+/' '-_' | tr -d '=\n')"
}

# The self-test, in a subshell of its own. A throwaway repository holds secrets made up now
# and kept only in memory, that repository and this run's temporary folder; it is scanned
# the same way as the real one. It fails unless:
#   - the workbench's rule finds a key, also on a line marked gitleaks:allow;
#   - one of gitleaks' own rules finds a token in its format (useDefault is in force);
#   - a key added only while merging is found (--remerge-diff is in force);
#   - the allowed emulator line in compose.yaml is not reported, a key on the next line is,
#     and the same emulator line in another file is (the allowlist's AND holds);
#   - no secret, nor 12 characters of one, appears in anything the scan wrote;
#   - a scan whose git fails, and a folder holding a .gitleaksignore, are refused.
self_test() (
  set -euo pipefail
  repo="$work/self-test"
  needles="$work/self-test.needles"
  tgit() {
    isolated git -C "$repo" -c user.name=secret-scan -c user.email=secret-scan@scan.example \
      -c commit.gpgsign=false -c core.hooksPath=/dev/null "$@"
  }
  fail() {
    echo "secret-scan: self-test failed: $1" >&2
    exit 1
  }
  # remember SECRET...: values that must never appear in the scan's output, with a slice of
  # 12 characters from each end of each.
  remember() {
    local value
    for value in "$@"; do
      printf '%s\n%s\n%s\n' "$value" "${value:0:12}" "${value:${#value}-12}" >>"$needles"
    done
  }

  sender_key=$(random_sender_key)
  marked_key=$(random_sender_key)
  merged_key=$(random_sender_key)
  pat_prefix="gh"
  token_body=$(random_alnum 36)
  token="${pat_prefix}p_${token_body}"
  allowed_value=$(random_generic_value)
  generic_value=$(random_generic_value)
  [ "${#allowed_value}" -eq 64 ] && [ "${#generic_value}" -eq 64 ] && [ "${#token_body}" -eq 36 ] ||
    fail "could not make up the values it needs"
  # A sender key's secret part follows "wbk_", eight hex characters and "_": 13 characters.
  remember "$sender_key" "${sender_key:13}" "$marked_key" "${marked_key:13}" \
    "$merged_key" "${merged_key:13}" "$token" "$token_body" "$allowed_value" "$generic_value"

  isolated git -c init.defaultBranch=main init -q "$repo"
  printf 'WORKBENCH_SENDER_KEY=%s\nSECOND_KEY=%s # gitleaks:allow\n' "$sender_key" "$marked_key" \
    >"$repo/sender.env"
  printf '%s\n' "$token" >"$repo/token.txt"
  emulator="AccountName=devstoreaccount1;AccountKey=$allowed_value"
  printf '%s\nAccountName=elsewhere;AccountKey=%s\n' "$emulator" "$generic_value" \
    >"$repo/compose.yaml"
  printf '%s\n' "$emulator" >"$repo/other.yaml"
  tgit add -f sender.env token.txt compose.yaml other.yaml
  tgit commit -q -m "Secrets made up for the self-test"
  tgit checkout -q -b side
  printf 'side\n' >"$repo/side.txt"
  tgit add -f side.txt
  tgit commit -q -m "A side branch"
  tgit checkout -q main
  tgit merge -q --no-ff --no-commit side >/dev/null 2>&1
  printf 'MERGED_KEY=%s\n' "$merged_key" >"$repo/merged.env"
  tgit add -f merged.env
  tgit commit -q -m "A merge that adds a key"

  report="$work/self-test.json"
  run_gitleaks "$repo" "--remerge-diff HEAD" "$report" "$work/self-test.log" ||
    fail "gitleaks could not scan the throwaway repository"
  print_findings "$report" >"$work/self-test.printed"
  print_log "$work/self-test.log" >>"$work/self-test.printed"

  # lines FILE [RULE]: the lines reported in FILE (by RULE only, if given), in order.
  lines() {
    jq -r --arg file "$1" --arg rule "${2:-}" \
      '[.[] | select(.File == $file and ($rule == "" or .RuleID == $rule)) | .StartLine]
       | sort | map(tostring) | join(" ")' "$report"
  }
  # The workbench's rule, also on the line marked gitleaks:allow.
  [ "$(lines sender.env workbench-sender-key)" = "1 2" ] ||
    fail "the added rule did not find both keys in sender.env (a gitleaks:allow comment must not hide one)"
  # One of gitleaks' own rules: any rule but ours.
  [ "$(jq '[.[] | select(.File == "token.txt" and .RuleID != "workbench-sender-key")] | length' "$report")" -gt 0 ] ||
    fail "gitleaks' own rules did not find a token in their format (is useDefault still true?)"
  [ "$(lines merged.env workbench-sender-key)" = "1" ] ||
    fail "a key added while merging was not found"
  [ "$(lines compose.yaml)" = "2" ] ||
    fail "in compose.yaml, only the key beside the allowed emulator line must be reported"
  [ "$(lines other.yaml)" = "1" ] ||
    fail "the emulator line must be reported outside the files it is allowed in"

  for file in "$work/self-test.log" "$work/self-test.printed" "$report"; do
    if grep -F -q -f "$needles" "$file"; then
      fail "a made-up secret, or part of one, appears in the scan's output ($(basename "$file"))"
    fi
  done

  if run_gitleaks "$repo" "no-such-revision" "$work/self-test-git.json" "$work/self-test-git.log"; then
    fail "a scan whose git command failed was not refused"
  fi
  : >"$repo/.gitleaksignore"
  if run_gitleaks "$repo" "--remerge-diff HEAD" "$work/self-test-ignore.json" \
    "$work/self-test-ignore.log" 2>/dev/null; then
    fail "a folder holding a .gitleaksignore was not refused"
  fi

  echo "secret-scan: self-test passed: secrets made up for this run were found by the added rule" \
    "(also on a line marked gitleaks:allow and in a merge), by gitleaks' own rules, and beside an" \
    "allowed line; a failed git run and a .gitleaksignore are refused; no secret, nor part of one," \
    "appears in the scan's output"
)

# Called outside any `||` or `if`, so that `set -e` holds inside it.
set +e
self_test
status=$?
set -e
if [ "$status" -ne 0 ]; then
  exit 2
fi
if [ "$mode" = self-test ]; then
  exit 0
fi

if [ "$(git -C "$root" rev-parse --is-shallow-repository)" = true ]; then
  echo "secret-scan: this clone is shallow, so its history cannot be scanned whole (CI: fetch-depth: 0)" >&2
  exit 2
fi

if [ "$mode" = all ]; then
  revisions=--all
  what="every branch and tag"
else
  revisions=HEAD
  what="the history reachable from HEAD"
fi
commits=$(git -C "$root" rev-list --count "$revisions")
version=$("$gitleaks" version)

refuse_ignore_file "$root" || exit 2
if ! run_gitleaks "$root" "--remerge-diff $revisions" "$work/report.json" "$work/report.log"; then
  echo "secret-scan: the scan did not complete, so its result cannot be trusted:" >&2
  if [ -s "$work/report.log" ]; then
    sed 's/^/secret-scan: gitleaks: /' "$work/report.log" >&2
  fi
  exit 2
fi
print_log "$work/report.log"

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
