#!/usr/bin/env bash
# The lists of old cases only get shorter: none has more lines than where this change left the
# branch it goes into. Lines are counted, not compared: a test may get a better name, and a
# function may move.
#
#   bash scripts/ci/lists-only-shrink.sh origin/main
set -euo pipefail
cd "$(dirname "$0")/../.."
base="$(git merge-base HEAD "$1")"
status=0
for list in api/tests/closer_look/old_places.txt web/e2e/old-cases.txt; do
  there="$(git ls-tree --name-only "$base" -- "$list")"
  if [ -z "$there" ]; then echo "$list is not on $1 yet: it comes in with this change."; continue; fi
  before="$(git show "$base:$list" | awk 'END { print NR }')"
  now="$(awk 'END { print NR }' "$list")"
  echo "$list has $now lines, and had $before."
  if ((now > before)); then
    echo "::error::$list has $now lines, and $before on $1. Put the new case right instead of listing it."
    status=1
  fi
done
exit "$status"
