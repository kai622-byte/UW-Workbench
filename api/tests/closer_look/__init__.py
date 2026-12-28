"""A closer look at everything the API's tests do, while they do it.

A pytest plugin that `conftest.py` registers. It needs no list of routes, queries or files:
what a test reaches is covered, so a new route is covered by its first test.

An ordinary run looks at the statements. With SEND_AGAIN=1 requests are sent again as well,
which some tests that count calls do not bear: that run is a job of its own, and only what
the closer look finds decides it.

`old_places.txt` holds a fingerprint of each place that was there when its rule came in. It
only gets shorter (scripts/ci/lists-only-shrink.sh). After code has moved, or a place was put
right, CLOSER_LOOK=write writes the lines of the run it is given to. WRITE stands that run on
a weekday, so that a test which fails only on a weekend does not stop it.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

from . import sent_again, statements
from .found import FOUND, Found, fingerprints, keep

OLD = Path(__file__).with_name("old_places.txt")
AGAIN = os.environ.get("SEND_AGAIN") == "1"
RULES = {"sent-twice", "odd-value"} if AGAIN else set(statements.RULES)
KIND = "again" if AGAIN else "look"
COMMAND = f"{'SEND_AGAIN=1 ' if AGAIN else ''}uv run pytest -n 4 --dist loadfile"
WEEKDAY = "2026-12-16T12:00"  # in the tests' own week (WEEK in conftest.py)
WRITE = f"TESTS_STAND_ON={WEEKDAY} CLOSER_LOOK=write {COMMAND}"
RAN = (pytest.ExitCode.OK, pytest.ExitCode.TESTS_FAILED)
SAID: list[str] = []
LEFT_OUT: list[int] = []  # how many tests -k, -m, --lf, --deselect or a skip left out
MISSED: list[str] = []  # what a run could not look at although it went on
ENDED: list[str] = []  # the tests that ran to their end
SENT: list[tuple[int, int]] = []  # by each process: odd values, and requests sent twice


def pytest_configure() -> None:
    statements.start()
    sent_again.start(AGAIN)


def pytest_deselected(items: list[Any]) -> None:
    LEFT_OUT.append(len(items))


def pytest_collectreport(report: pytest.CollectReport) -> None:
    """With workers, a run goes on without a file it cannot import."""
    if report.failed:
        MISSED.append("a test file could not be read")
    if report.skipped:
        LEFT_OUT.append(1)


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node: Any) -> None:
    """The main process gathers what each worker found."""
    output = getattr(node, "workeroutput", {})
    if "closer_look" not in output:
        MISSED.append("a worker was lost, and with it what it had found")
    LEFT_OUT.extend(output.get("left_out", []))
    SENT.append(output.get("sent", (0, 0)))
    for found in output.get("closer_look", []):
        keep(Found(**found))


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    if report.skipped:
        LEFT_OUT.append(1)
    if report.failed and report.when != "call":
        MISSED.append("the set-up or tear-down of a test broke")
    if report.when == "teardown":
        ENDED.append(report.nodeid)


def every_test(config: Any, collected: int, left_out: list[int]) -> bool:
    """Only a run of every test reaches every place."""
    some = left_out or any(config.getoption(o, None) for o in ("ignore", "ignore_glob", "lf"))
    return bool(collected and not some and config.args == config.getini("testpaths"))


def no_answer(session: pytest.Session, again: bool) -> str:
    """Why a run cannot tell what the tests' requests show; empty if it can."""
    failed, collected = session.testsfailed, session.testscollected
    if MISSED:
        return MISSED[0]
    if session.exitstatus not in RAN or len(ENDED) < collected:
        return "it ended early or ran no test"
    if not again:
        return "a test failed, and stopped before it had asked for everything" if failed else ""
    if failed * 20 > collected:  # some tests do not bear it; many mean something else is wrong
        return "more than one test in twenty failed"
    # A whole run sends more than 2,000 values, and some 400 requests twice.
    fewest = min(sum(values) for values in zip(*SENT, strict=True))
    return "hardly a request was sent again" if fewest * 100 < collected else ""


def judged(found: list[Found], old: set[str], whole: bool, public: bool) -> list[str]:
    """What to say about a run. `whole`: it reached every place, so one not seen is gone."""
    here = fingerprints(found)
    new = {
        f"{f.at} [{f.rule}] {f.say}"
        for mark, lines in here.items()
        if mark not in old
        for f in lines
    }
    gone = old - set(here) if whole else set()
    said = sorted(new)
    if public and new:
        said = [f"{len(set(here) - old)} new. This log does not say where. Yours does: {COMMAND}"]
    elif new:
        said.append(f"Put it right. If the code only moved, write the list anew: {WRITE}")
    if gone:
        said.append(f"{len(gone)} on the list are gone. Write it anew: {WRITE}")
    return said


@pytest.hookimpl(tryfirst=True)
def pytest_sessionfinish(session: pytest.Session) -> None:
    config = session.config
    if hasattr(config, "workeroutput"):
        config.workeroutput["closer_look"] = [vars(f) for f in FOUND.values()]
        config.workeroutput["left_out"] = LEFT_OUT
        config.workeroutput["sent"] = sent_again.how_many()
        return
    SENT.append(sent_again.how_many())
    here = [f for f in FOUND.values() if f.rule in RULES]
    lines = OLD.read_text(encoding="utf-8").splitlines()
    old = {line.split(" ")[1] for line in lines if line.startswith(KIND)}
    every = every_test(config, session.testscollected, LEFT_OUT)
    why = no_answer(session, AGAIN)
    if os.environ.get("CLOSER_LOOK") == "write":
        if every and not why:
            kept = [line for line in lines if not line.startswith(KIND)]
            text = "\n".join(sorted({*kept, *(f"{KIND} {mark}" for mark in fingerprints(here))}))
            OLD.write_text(text + "\n", encoding="utf-8")
        else:
            why = why or "it was a run of some tests"
            SAID.append(f"Not written: {why}. This works on every day of the week: {WRITE}")
    else:
        # A test that is disturbed may never get to its place.
        whole = every and not AGAIN and not why
        SAID.extend(judged(here, old, whole, os.environ.get("GITHUB_ACTIONS") == "true"))
        if why and (AGAIN or MISSED):
            SAID.append(f"This run says nothing: {why}.")
    # Only "some tests failed" is decided here. A run that ended in another way keeps its code.
    if session.exitstatus in RAN and (SAID or AGAIN):
        session.exitstatus = pytest.ExitCode.TESTS_FAILED if SAID else pytest.ExitCode.OK


def pytest_terminal_summary(terminalreporter: Any) -> None:
    if SAID:
        terminalreporter.section("closer look: what the tests' requests showed")
        terminalreporter.write_line("\n".join(SAID))
