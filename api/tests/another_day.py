"""The whole set as of another moment: what makes such a run count (scripts/ci/another-day.sh).

A pytest plugin (`-p another_day`). The script moves the database's clock and conftest.py the
program's. Here each process that has a database looks where both truly stand, every process
says where it stood at its end, and the main one looks at what was run. A run on the wrong day,
on two clocks or of some tests only is red.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Generator, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import Engine, text

OFFICE = ZoneInfo("America/New_York")
FOLLOW_UP = "api/tests/test_followups.py::test_reassignment_withholds_entire_follow_up"
# Why a test may fail on a weekend: no brief is written, so what stands in it is empty. The
# same test failing at any other place is a failure like all others.
NO_BRIEF = pytest.RaisesExc(AssertionError, match=r"^assert '[^']+' in '\{\}'")


@dataclass(frozen=True)
class Day:
    what: str
    is_it: Callable[[datetime], bool]
    # The tests known to fail there, and no others. One that passes, is gone or fails in
    # another way makes the run red: then it leaves this list.
    fail: tuple[str, ...] = ()


DAYS = {
    "2026-12-19T20:30": Day(
        "a Saturday",
        lambda day: day.weekday() == 5,
        (f"{FOLLOW_UP}[False]", f"{FOLLOW_UP}[True]"),
    ),
    "2026-12-31T20:30": Day("December 31", lambda day: (day.month, day.day) == (12, 31)),
}
NAMED = os.environ.get("TESTS_STAND_ON", "")
# By each process with a database, as soon as it has it: program, database, last row written.
STOOD: list[tuple[str, str, str]] = []
ENDED: list[str] = []  # by every process, at its end: the program
FAILED_AS_KNOWN: set[str] = set()
LEFT_OUT: set[str] = set()  # by -k, -m, --deselect or a skip
MARKED: set[str] = set()  # with xfail, by somebody else than this file
SAID: list[str] = []


def elsewhere(day: Day, program: datetime) -> str:
    """Why the program is not on `day`; empty if it is."""
    here = program.astimezone(OFFICE)
    if not day.is_it(here):
        return f"the program stood on {here:%A, %B %-d, %Y}, which is not {day.what}"
    if here.date() == program.astimezone(UTC).date():
        return f"at {here:%H:%M} in New York it is the same day in UTC"
    return ""


def wrong(day: Day, program: datetime, database: datetime, written: datetime) -> str:
    """Why these clocks are not those of `day`; empty if they are."""
    if why := elsewhere(day, program):
        return why
    if abs(database - program) > timedelta(seconds=30):
        return f"the database's clock said {database:%Y-%m-%d %H:%M} UTC"
    # What a column fills in by itself, and not only what a statement asks for.
    if not timedelta(0) <= database - written < timedelta(hours=1):
        return f"the database wrote its last submission on {written:%Y-%m-%d %H:%M} UTC"
    return ""


def clocks(engine: Engine) -> tuple[datetime, datetime, datetime]:
    with engine.connect() as connection:
        database, written = connection.execute(
            text("select now(), max(created_at) from submission")
        ).one()
    return datetime.now(UTC), database.astimezone(UTC), written.astimezone(UTC)


@pytest.hookimpl(wrapper=True)
def pytest_fixture_setup(fixturedef: Any) -> Generator[None, Any, Any]:
    """Each process, as soon as it has its database."""
    made = yield
    if fixturedef.argname == "engine":
        program, database, written = clocks(made)
        STOOD.append((program.isoformat(), database.isoformat(), written.isoformat()))
    return made


def known() -> tuple[str, ...]:
    return DAYS[NAMED].fail if NAMED in DAYS else ()


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if item.nodeid in known():
            item.add_marker(pytest.mark.xfail(strict=True, raises=NO_BRIEF, reason="DAYS"))


def pytest_deselected(items: list[pytest.Item]) -> None:
    LEFT_OUT.update(item.nodeid for item in items)


def pytest_collectreport(report: pytest.CollectReport) -> None:
    if report.skipped:
        LEFT_OUT.add(report.nodeid)


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    marked = hasattr(report, "wasxfail")
    if marked and report.nodeid not in known():
        MARKED.add(report.nodeid)
    elif report.skipped:
        (FAILED_AS_KNOWN if marked else LEFT_OUT).add(report.nodeid)


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node: Any) -> None:
    output = getattr(node, "workeroutput", {})
    STOOD.extend(tuple(clock) for clock in output.get("stood", []))
    ENDED.extend(output.get("ended", []))
    LEFT_OUT.update(output.get("not_run", []))


def does_not_count(session: pytest.Session) -> Iterable[str]:
    """Why this run says nothing about its day."""
    import closer_look  # not above: conftest.py registers it, and it is loaded as a plugin first

    if NAMED not in DAYS:
        yield f"no day is known for '{NAMED}': {', '.join(DAYS)}"
        return
    day = DAYS[NAMED]
    if not STOOD:
        yield "nobody looked where the clocks stood"
    for clock in STOOD:
        if why := wrong(day, *map(datetime.fromisoformat, clock)):
            yield why
    for program in ENDED:
        if why := elsewhere(day, datetime.fromisoformat(program)):
            yield f"when a process ended, {why}"
    if closer_look.MISSED:
        yield closer_look.MISSED[0]
    elif len(closer_look.ENDED) < session.testscollected or not session.testscollected:
        yield "it ended early or ran no test"
    if gone := sorted({*day.fail} - FAILED_AS_KNOWN):
        yield f"known to fail here, and did not, or not as known: {', '.join(gone)}"
    if LEFT_OUT:
        yield f"{len(LEFT_OUT)} left out, for example {min(LEFT_OUT)}"
    if MARKED:
        yield f"marked xfail, and here only the tests in DAYS may fail: {', '.join(sorted(MARKED))}"
    if not closer_look.every_test(session.config, session.testscollected, []):
        yield "it was a run of some tests"


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session: pytest.Session) -> None:
    ENDED.append(datetime.now(UTC).isoformat())
    if hasattr(session.config, "workeroutput"):
        session.config.workeroutput["stood"] = STOOD
        session.config.workeroutput["ended"] = ENDED
        session.config.workeroutput["not_run"] = sorted(LEFT_OUT)
        return
    import closer_look

    SAID.extend(dict.fromkeys(does_not_count(session)))
    if SAID and session.exitstatus in closer_look.RAN:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


def pytest_terminal_summary(terminalreporter: Any) -> None:
    terminalreporter.section("another day")
    for program, database, written in STOOD:
        here = datetime.fromisoformat(program).astimezone(OFFICE)
        terminalreporter.write_line(
            f"{here:%A, %B %-d, %Y, %H:%M} in New York. In UTC, program {program[:19]},"
            f" database {database[:19]}, last submission written {written[:19]}"
        )
    if ENDED:
        last = datetime.fromisoformat(max(ENDED)).astimezone(OFFICE)
        terminalreporter.write_line(f"Ended on {last:%A, %B %-d, %Y, %H:%M} in New York.")
    terminalreporter.write_line(f"Known to fail, and failed: {len(FAILED_AS_KNOWN)}.")
    for why in SAID:
        terminalreporter.write_line(f"This run does not count: {why}.")
