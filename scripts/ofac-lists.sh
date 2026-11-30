#!/usr/bin/env bash
# make ofac-lists: download OFAC's SDN and consolidated lists, keep them if they are a
# publication not held before (by their dates, counts and content), and print their
# dates and counts (depth contract section 21, OF5 and OF12). For a person to run when
# they want the lists now; the tick's job does it once a day while LIVE_SANCTIONS_LISTS
# is on. Not run by `make check` or CI. Sends no name, reference or person: only requests
# for the four files, with a fixed client name and no contact detail.
set -euo pipefail
cd "$(dirname "$0")/../api"
exec uv run python -m app.outside.sanctions
