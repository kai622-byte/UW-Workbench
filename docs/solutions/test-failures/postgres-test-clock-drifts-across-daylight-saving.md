---
title: The PostgreSQL test clock drifts by an hour across daylight saving time
date: 2026-12-30
category: test-failures
module: scripts/ci/another-day.sh
problem_type: test_failure
component: testing_framework
symptoms:
  - "The same simulated evening works in UTC but fails on a PostgreSQL server using New York time"
  - "Python and the database disagree by an hour when the run crosses a seasonal clock change"
root_cause: logic_error
resolution_type: test_fix
severity: medium
tags: [postgresql, daylight-saving-time, dst, time-machine, pytest, utc, test-clock]
---

# The PostgreSQL test clock drifts by an hour across daylight saving time

## Problem

The workbench runs its Python tests as of a specified evening in New York. A run started in summer and moved to December could put PostgreSQL an hour away from Python. The same run could pass on a UTC server. The difference came from how the test harness moved time.

## Why the clocks diverged

The old database offset included calendar days. PostgreSQL adds a day to a timestamp with time zone using the session's calendar. New York has a 23-hour day in March and a 25-hour day in November. In UTC, both look like ordinary days, so a UTC-only check hides the error.

These results are reproducible in a PostgreSQL session set to `America/New_York`.

| Local start | Add one calendar day | Add 24 elapsed hours |
| --- | --- | --- |
| March 7, 2026 at noon | March 8 at noon | March 8 at 1 p.m. |
| October 31, 2026 at noon | November 1 at noon | November 1 at 11 a.m. |

The distinction matters twice. The requested evening is a **local calendar time**. Once that identifies an instant, both clocks must advance by **elapsed seconds**.

## Solution

[The test launcher](../../../scripts/ci/another-day.sh) records one start time in `TESTS_STARTED` and sets `PGTZ=UTC`. In the disposable test database it shifts the transaction timestamp by the difference between the target and start instants. The SQL expression in the launcher is

```sql
transaction_timestamp()
  + make_interval(secs => extract(epoch from timestamptz '$moment America/New_York') - $TESTS_STARTED)
```

The shell supplies both variables. [The pytest configuration](../../../api/tests/conftest.py) converts the same target to UTC and adds the seconds since the shared start. A worker that starts after seeding therefore joins the clock already in progress.

## Diagnosing a failure

1. Check the requested date in New York. At 8:30 p.m. on December 31, 2026, UTC is already in the next year. That difference is intentional.
2. Compare Python's UTC time with a fresh database `now()`. An hour of drift across a seasonal boundary points to calendar arithmetic. Drift that grows with worker startup time points to separate starting instants.
3. Check a stored timestamp too. [The run check](../../../api/tests/another_day.py) compares the program and database within 30 seconds, then checks that the newest submission was written within the preceding hour. If only the stored time fails, inspect how the column gets its default.

## Prevention

Keep both session zones in [the regression tests](../../../api/tests/test_another_day.py). The test starts 100, 200 and 300 days before each target and compares the actual elapsed interval. Run the focused check from the repository root with a local test PostgreSQL server available.

```sh
uv run pytest api/tests/test_another_day.py -k 'clock or clocks'
```

The fix landed in [UW-Workbench #189](https://github.com/kai622-byte/UW-Workbench/pull/189).
