"""One run of the tests in several parts, each on a machine of its own: PART=2/4.

A pytest plugin that `conftest.py` registers. Every part reads all test files and divides them
by the same rule, so a new file belongs to a part without being entered anywhere. The closer look
goes by whole files, because their order decides what it sends again; every other run by tests.
What a part knew of and what it ran goes to PART_RECORD, and the last job of the run
(scripts/ci/all_parts.py) is red unless the parts together ran every test, each of them once.
"""

from __future__ import annotations

import json
import os
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pytest
from closer_look import AGAIN, EVERYWHERE

# Seconds of the heaviest files in the closer look. Only for parts of about equal length: a file
# that is missing here counts as OTHER, and a number that has grown old costs time, never a test.
# A number above LONG does more: the file is taken apart and goes first, so the closer look may
# send other requests again.
HEAVY = {
    "test_who_may_do_what.py": 63,
    "test_portfolio_exposure.py": 60,
    "test_closer_look.py": 56,
    "test_another_day.py": 42,
    "test_tier_score_readings.py": 40,
    "test_depth_machinery.py": 31,
    "test_ingestion.py": 30,
    "test_draft_changes.py": 25,
    "test_clearance.py": 24,
    "test_standing_switch.py": 24,
    "test_limited_reader.py": 19,
    "test_portfolio.py": 19,
    "test_triage_scoring_depth.py": 15,
    "test_follow_on.py": 15,
    "test_intake.py": 14,
    "test_triage.py": 12,
    "test_portfolio_depth.py": 11,
    "test_clearance_refusals.py": 10,
    "test_approval.py": 9,
    "test_web_contract.py": 9,
    "test_agent_run.py": 9,
    "test_operations.py": 9,
    "test_agent_foundry.py": 9,
    "test_module_boundaries.py": 8,
}
OTHER, LONG = 2, 50
ALL = pytest.StashKey[list[str]]()
KNEW: list[list[str]] = []
RAN: list[str] = []
SKIPPED: list[str] = []


def deal(names: Iterable[str], parts: int) -> list[set[str]]:
    """These tests, dealt out: whole files, the heaviest first, each to the part with least. Only
    a file above LONG goes test by test, or the worker that has it would hold up its part."""
    files: dict[str, list[str]] = {}
    for name in names:
        files.setdefault(name.split("::")[0], []).append(name)
    dealt, load = [set[str]() for _ in range(parts)], [0.0] * parts
    weigh = {file: HEAVY.get(Path(file).name, OTHER) for file in files}
    for file in sorted(files, key=lambda f: (-weigh[f], f)):
        if weigh[file] > LONG:
            for n, name in enumerate(files[file]):
                dealt[n % parts].add(name)
            load = [least + weigh[file] / parts for least in load]
        else:
            least = load.index(min(load))
            dealt[least].update(files[file])
            load[least] += weigh[file]
    return dealt


def which() -> tuple[int, int]:
    part, parts = (int(n) for n in os.environ.get("PART", "1/1").split("/"))
    if not 1 <= part <= parts:
        raise pytest.UsageError(f"PART={part}/{parts} is no part")
    return part, parts


def own(names: list[str]) -> set[str]:
    """The tests of this part: every third of three, and for the closer look as dealt out above."""
    part, parts = which()
    return deal(names, parts)[part - 1] if AGAIN else set(names[part - 1 :: parts])


def pytest_configure(config: pytest.Config) -> None:
    if which()[1] > 1:
        config.option.loadscopereorder = False  # xdist keeps the order made below


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    names = [item.nodeid for item in items]
    # A file that was skipped as a whole has no test that could be missed: it is named among
    # the known itself, in every part, and so never ran.
    config.stash[ALL] = names + SKIPPED
    if which()[1] == 1:
        return
    mine = own(names)
    if not AGAIN:
        # With the tests that every part runs (closer_look), and the heaviest files first.
        mine.update(EVERYWHERE.read_text(encoding="utf-8").splitlines())
        items[:] = sorted(
            (item for item in items if item.nodeid in mine),
            key=lambda item: -HEAVY.get(item.path.name, OTHER),
        )
        return
    # Said to be left out: the closer look must not take a part for a run of every test, or it
    # reports the places that only other parts reach as gone, and CLOSER_LOOK=write drops them.
    config.hook.pytest_deselected(items=[item for item in items if item.nodeid not in mine])
    # The closer look tries an odd value on the first request that has the field, and a change
    # twice for the first five of a route: the order of the files decides in which situation. So
    # the whole files keep the order xdist gives them in an undivided run, most tests first and
    # ties as collected. Only a file dealt out test by test goes in front of them, for its time.
    tests = Counter(name.split("::")[0] for name in names)
    items[:] = sorted(
        (item for item in items if item.nodeid in mine),
        key=lambda item: (
            HEAVY.get(item.path.name, OTHER) <= LONG,
            -tests[item.nodeid.split("::")[0]],
        ),
    )


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node: Any) -> None:
    if (knew := getattr(node, "workeroutput", {}).get("knew", [])) not in KNEW:
        KNEW.append(knew)


def pytest_collectreport(report: pytest.CollectReport) -> None:
    if report.skipped:
        SKIPPED.append(report.nodeid)


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    """A skipped test ends too, and has not run; nor has one that failed as expected."""
    if report.when == "call" and not report.skipped:
        RAN.append(report.nodeid)


def pytest_sessionfinish(session: pytest.Session) -> None:
    knew = session.config.stash.get(ALL, [])
    if hasattr(session.config, "workeroutput"):
        session.config.workeroutput["knew"] = knew
        return
    if not KNEW:  # without workers this process collected them
        KNEW.append(knew)
    if record := os.environ.get("PART_RECORD"):
        day = session.config.pluginmanager.get_plugin("another_day")
        ran = RAN + sorted(day.FAILED_AS_KNOWN if day else [])
        if not AGAIN:  # what every part runs counts in one
            ran = [name for name in ran if name in own(KNEW[0])]
        kind = "closer-look" if AGAIN else day.NAMED if day else "tests"
        said = {"kind": kind, "part": which(), "knew": KNEW, "ran": ran}
        Path(record).write_text(json.dumps(said), encoding="utf-8")
