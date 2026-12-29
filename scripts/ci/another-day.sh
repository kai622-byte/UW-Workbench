#!/usr/bin/env bash
# The whole set of Python tests as of another moment, program and database on one clock.
#
#   bash scripts/ci/another-day.sh 2026-12-19T20:30    # New York time; with PART=2/3, as a job in CI
#
# The database is made anew each time and dropped at the end. Its name comes from this checkout
# and the moment (and PART): two of them can run at once, and the next run finds what a
# stopped one left. ANOTHER_DAY_DATABASE_URL names another server or database. Which moments
# there are, and what makes a run count: api/tests/another_day.py.
set -euo pipefail
cd "$(dirname "$0")/../.."

moment="${1:?Which moment, in New York time? For example 2026-12-19T20:30}"
url="${ANOTHER_DAY_DATABASE_URL:-postgresql://workbench:workbench@localhost:5432/run_$(printf %s "$(pwd -P) $moment${PART:+ $PART}" | cksum | cut -d' ' -f1)_another_day}"
# Inside this database now() is replaced for good. So its name says what it is, and no other is taken.
[[ "$url" =~ ^postgres(ql)?://[^/?#]+/([a-z][a-z0-9_]{0,30}_another_day)$ ]] || { echo "Nothing was done. The run drops the database it is given and moves its clock, so name one as postgresql://server/name: small letters, digits and _, 43 at most, ending in _another_day." >&2; exit 2; }
database="${BASH_REMATCH[2]}" server="${url%/*}/postgres"
# What the shell says of a server would come before the address, and what it says to pytest
# could leave tests out or let them fail.
unset "${!PG@}" "${!PYTEST_@}" SEND_AGAIN CLOSER_LOOK
drop() { # the database, and the copies that conftest.py makes of it
  psql -XqAt "$server" -c "select datname from pg_database where datname ~ '^${database}(_gw[0-9]+)?(_seeded)?\$'" |
    while read -r name; do psql -Xq "$server" -c "drop database if exists \"$name\" with (force)"; done
}
drop # what a stopped run left
trap 'pkill -P $$ || true; drop' EXIT # a stopped script takes its tests with it
psql -Xq "$server" -c "create database $database"
# Both clocks count from this instant (conftest.py takes TESTS_STARTED as it is). And every
# session of the database stands in UTC, as on GitHub, whatever this server's own zone is.
TESTS_STARTED="$(date +%s)"
export PGTZ=UTC TESTS_STARTED TESTS_STAND_ON="$moment" TEST_DATABASE_URL="postgresql+psycopg://${url#*://}"
# In place of PostgreSQL's own now(), and in this database and its copies alone. In seconds: a
# difference in days would be added by the session's calendar, where the clocks change.
psql -Xq "$url" -c "create or replace function pg_catalog.now() returns timestamptz
  language sql stable parallel safe as \$\$ select transaction_timestamp()
  + make_interval(secs => extract(epoch from timestamptz '$moment America/New_York') - $TESTS_STARTED) \$\$"
PYTHONPATH=api/tests uv run --no-env-file pytest -p another_day -n 4 --dist loadfile --durations=20
