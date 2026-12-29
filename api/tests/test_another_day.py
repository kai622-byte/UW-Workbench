"""When a run as of another moment counts (another_day.py): small runs, each short of one thing."""

from __future__ import annotations

import json
import os
import re
import runpy
import shutil
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from another_day import DAYS, OFFICE, wrong
from sqlalchemy import NullPool, create_engine, make_url, text

SATURDAY, LAST = "2026-12-19T20:30", "2026-12-31T20:30"
ROOT = Path(__file__).parents[2]
LAST_JOB = runpy.run_path(str(ROOT / "scripts/ci/all_parts.py"))


def _at(moment: str) -> datetime:
    return datetime.fromisoformat(moment).replace(tzinfo=OFFICE).astimezone(UTC)


@pytest.mark.parametrize(
    ("named", "program", "database", "written", "why"),
    [
        (SATURDAY, SATURDAY, SATURDAY, SATURDAY, ""),
        (LAST, LAST, LAST, LAST, ""),
        # Another day than the one named, on both clocks alike.
        (SATURDAY, LAST, LAST, LAST, "on Thursday, December 31, 2026, and not on Saturday, Dec"),
        (LAST, SATURDAY, SATURDAY, SATURDAY, "and not on Thursday, December 31, 2026"),
        # One of the same kind: the next Saturday, and the December 31 before.
        (SATURDAY, *["2026-12-26T20:30"] * 3, "on Saturday, December 26, 2026, and not on"),
        (LAST, *["2025-12-31T20:30"] * 3, "on Wednesday, December 31, 2025, and not on"),
        # The right day, at an hour when New York and UTC have the same one.
        (SATURDAY, "2026-12-19T12:00", "2026-12-19T12:00", "2026-12-19T12:00", "same day in UTC"),
        (LAST, "2026-12-31T18:59", "2026-12-31T18:59", "2026-12-31T18:59", "same day in UTC"),
        # Only the program moved; or its statements too, but not what a column fills in.
        (
            LAST,
            LAST,
            "2026-12-28T12:00",
            "2026-12-28T12:00",
            "the database's clock said 2026-12-28",
        ),
        (LAST, LAST, LAST, "2026-12-28T12:00", "wrote its last submission on 2026-12-28"),
        (
            SATURDAY,
            SATURDAY,
            SATURDAY,
            "2026-12-28T12:00",
            "wrote its last submission on 2026-12-28",
        ),
        (LAST, LAST, "2026-12-31T20:31", "2026-12-31T20:30", "the database's clock said"),
    ],
)
def test_both_clocks_stand_on_the_day_that_was_named(
    named: str, program: str, database: str, written: str, why: str
) -> None:
    said = wrong(named, _at(program), _at(database), _at(written))
    assert why in said and bool(why) == bool(said), said


FAILS = """import pytest, uuid
@pytest.mark.parametrize("copied", [False, True])
def test_known(copied):
    assert str(uuid.uuid4()) in str({})
"""
MARK = '@pytest.mark.xfail(reason="other")\n@pytest.mark.p'
NEVER_RUN = MARK.replace(")", ", run=False)", 1)
RIGHT = "def test_a(engine): pass\ndef test_b(): pass\n"
LATER = """import time_machine
def test_c(): time_machine.travel("2026-12-20T05:00Z").start()
"""
# The program's clock is truly moved, the database's is a stand-in. OFF_... puts one of them
# elsewhere, in every process or in the worker that is named.
CONFTEST = """import os, pytest, time_machine, another_day
from datetime import UTC, datetime
known = {f"api/tests/test_known.py::test_known[{copied}]" for copied in (False, True)}
another_day.DAYS["2026-12-19T20:30"] = frozenset(known)
def at(moment):
    return datetime.fromisoformat(moment).replace(tzinfo=another_day.OFFICE).astimezone(UTC)
here = os.environ.get("PYTEST_XDIST_WORKER")
clocks = ("PROGRAM", "DATABASE", "WRITTEN") if os.environ.get("OFF_WORKER", here) == here else ()
off = {c: at(os.environ[f"OFF_{c}"]) for c in clocks if f"OFF_{c}" in os.environ}
def pytest_configure():
    moment = off.get("PROGRAM", at(os.environ["TESTS_STAND_ON"]))
    time_machine.travel(moment, tick=True).start()
def stand_in(engine):
    now = datetime.now(UTC)
    return now, off.get("DATABASE", now), off.get("WRITTEN", now)
another_day.clocks = stand_in
@pytest.fixture(scope="session")
def engine(): return None
"""
LOST = """
@pytest.hookimpl(tryfirst=True)
def pytest_sessionfinish():
    if os.environ.get("PYTEST_XDIST_WORKER") == "gw1":
        os._exit(3)
"""


@pytest.mark.parametrize(
    ("moment", "files", "options", "code", "why"),
    [
        (SATURDAY, {}, ["-n", "2"], 0, "Known to fail, and failed: 2."),
        (LAST, {"test_known": "def test_a(): pass"}, ["-n", "2"], 0, "and failed: 0."),
        # The two known cases are known on a Saturday alone, both of them, and in that way.
        (LAST, {}, [], 1, "2 failed"),
        (SATURDAY, {"test_known": FAILS.replace("{}", "'' if copied else {}")}, [], 1, "as known:"),
        (SATURDAY, {"test_known": FAILS.replace("in str({})", "in str({}) or not copied")}, [], 1,
         "XPASS(strict)"),
        (SATURDAY, {"test_known": FAILS.replace("str({})", "1 / 0")}, [], 1, "2 failed"),
        (SATURDAY, {"test_known": FAILS.replace("test_known", "test_new")}, [], 1, "as known: api"),
        (SATURDAY, {"test_more": "def test_c(): assert False"}, [], 1, "1 failed"),
        # Another mark, another end or another text that is not there does not count for them.
        (SATURDAY, {"test_known": FAILS.replace("@pytest.mark.p", MARK)}, ["-n", "2"], 1,
         "not by DAYS: api/tests/test_known.py::test_known[False]"),
        (SATURDAY, {"test_known": FAILS.replace("@pytest.mark.p", NEVER_RUN)}, [], 1, "as known:"),
        (SATURDAY, {"test_known": FAILS.replace("assert", "pytest.xfail('other')  #")}, [], 1,
         "not as known: api"),
        (SATURDAY, {"test_known": FAILS.replace("str(uuid.uuid4())", "'Priya'")}, [], 1,
         "2 failed"),
        # Something was not run, or a mark lets it fail.
        (SATURDAY, {}, ["-n", "2", "-k", "not test_b"], 1, "1 left out, for example api/tests/te"),
        (SATURDAY, {"test_more": "import pytest; pytest.skip('', allow_module_level=True)"},
         ["-n", "2"], 1, "1 left out"),
        (SATURDAY, {"test_more": "import pytest\ndef test_c(): pytest.skip('')"}, [], 1, "1 left"),
        (SATURDAY, {"test_more": "import pytest\n@pytest.mark.xfail\ndef test_c(): assert False"},
         ["-n", "2"], 1, "not by DAYS: api/tests/test_more.py::test_c."),
        (SATURDAY, {"test_more": "import pytest\n@pytest.mark.xfail\ndef test_c(): pass"},
         [], 1, "marked xfail"),
        (SATURDAY, {"test_more": "import pytest, another_day\n"
                    "@pytest.mark.xfail(reason=another_day.WHY)\ndef test_c(): assert False"},
         [], 1, "not by DAYS: api/tests/test_more.py::test_c."),
        (SATURDAY, {}, ["api/tests/test_known.py", "api/tests/test_right.py"], 1, "some tests"),
        (SATURDAY, {}, ["-k", "no_such_test"], 5, "ran no test"),
        (SATURDAY, {}, ["-n", "2", "-k", "no_such_test"], 5, "ran no test"),
        (SATURDAY, {}, ["-n", "2", "--collect-only"], 1, "ran no test"),
        (SATURDAY, {"test_more": "import no_such_module"}, ["-n", "2"], 1, "count: a test file"),
        (SATURDAY, {"test_more": "import os\ndef test_c(): os._exit(3)"},
         ["-n", "2"], 1, "count: a worker"),
        # This worker is lost after its last test, and every test has passed.
        (LAST, {"test_known": "def test_a(): pass", "conftest": CONFTEST + LOST},
         ["-n", "2"], 1, "count: a worker was lost"),
        # Nobody looked, or the day is none of those, or it was over before the run was.
        (SATURDAY, {"test_right": "def test_a(): pass"}, ["-n", "2"], 1, "nobody looked"),
        ("2026-12-20T20:30", {"test_known": ""}, [], 1, "no day is known for '2026-12-20"),
        (SATURDAY, {"test_more": LATER}, [], 1, "ended, the program stood on Sunday, December 20"),
    ],
)  # fmt: skip
def test_a_run_counts_only_if_it_ran_everything_on_its_day(
    tmp_path: Path, moment: str, files: dict[str, str], options: list[str], code: int, why: str
) -> None:
    ended, said = _small(tmp_path, moment, files, options)
    assert ended == code and why in said, said


@pytest.mark.parametrize(
    ("clock", "stood", "why"),
    [
        ("PROGRAM", "2026-12-16T20:30", "the program stood on Wednesday, December 16, 2026"),
        ("DATABASE", "2026-12-28T12:00", "the database's clock said 2026-12-28"),
        ("WRITTEN", "2026-12-28T12:00", "wrote its last submission on 2026-12-28"),
    ],
)
@pytest.mark.parametrize(
    ("workers", "where"), [([], {}), (["-n", "2"], {}), (["-n", "2"], {"OFF_WORKER": "gw1"})]
)
def test_a_clock_that_did_not_move_is_red_though_every_test_passed(
    tmp_path: Path, clock: str, stood: str, why: str, workers: list[str], where: dict[str, str]
) -> None:
    files = {
        "test_known": "def test_a(engine): pass",
        "test_right": RIGHT.replace("()", "(engine)"),
    }
    ended, said = _small(tmp_path, LAST, files, workers, **{f"OFF_{clock}": stood}, **where)
    assert "3 passed" in said and "failed" not in said.split("another day")[0], said
    assert ended == 1 and why in said, said


ONE_LOOKS = """import os
def test_a(request):
    if os.environ["PYTEST_XDIST_WORKER"] == "gw0":
        request.getfixturevalue("engine")
def test_b(request): test_a(request)
"""


def test_a_process_without_a_database_says_where_it_stood_too(tmp_path: Path) -> None:
    off = {"OFF_PROGRAM": "2026-12-16T20:30", "OFF_WORKER": "gw1"}
    files = {"test_known": "", "test_right": ONE_LOOKS}
    ended, said = _small(tmp_path, LAST, files, ["-n", "2"], **off)
    assert "2 passed" in said and said.count("last submission written") == 1, said
    assert ended == 1 and "when a process ended, the program stood on Wednesday" in said, said


PLUGINS = ("-p", "another_day", "-p", "closer_look", "-p", "parts")


def _small(
    folder: Path, moment: str, files: dict[str, str], options: list[str], **off: str
) -> tuple[int, str]:
    tests = Path(__file__).parent
    for name in ("closer_look", "another_day.py", "parts.py"):
        (shutil.copytree if (tests / name).is_dir() else shutil.copy)(tests / name, folder / name)
    # A place that no test here reaches: on the Saturday none is called gone, in no part either.
    listed = f"look {'0' * 16}\n" if moment == SATURDAY else ""
    (folder / "closer_look" / "old_places.txt").write_text(listed)
    (folder / "closer_look" / "in_every_part.txt").write_text("")
    (folder / "pytest.ini").write_text("[pytest]\ntestpaths = api/tests\n")
    (folder / "api" / "tests").mkdir(parents=True)
    files = {"conftest": CONFTEST, "test_known": FAILS, "test_right": RIGHT, **files}
    for name, body in files.items():
        (folder / "api" / "tests" / f"{name}.py").write_text(body)
    ours = ("PYTEST", "TESTS_", "PART", "SEND_AGAIN", "CLOSER_LOOK", "GITHUB_ACTIONS", "OFF_")
    clean = {k: v for k, v in os.environ.items() if not k.startswith(ours)}
    done = subprocess.run(
        [sys.executable, "-m", "pytest", *PLUGINS, *options],
        cwd=folder,
        env={**clean, **off, "PYTHONPATH": str(folder), "TESTS_STAND_ON": moment},
        capture_output=True,
        text=True,
        timeout=120,
    )
    return done.returncode, done.stdout + done.stderr


@pytest.mark.parametrize(
    ("part", "known", "code", "why"),
    [
        # One known case in each of two parts, and none in the third.
        ("1/3", FAILS, 0, "Known to fail, and failed: 1."),
        ("2/3", FAILS, 0, "Known to fail, and failed: 1."),
        ("3/3", FAILS, 0, "Known to fail, and failed: 0."),
        # One that passes is red in its own part, and one that is gone in each.
        ("2/3", FAILS.replace("in str({})", "in str({}) or copied"), 1, "XPASS(strict)"),
        ("1/3", FAILS.replace("test_known", "test_new"), 1, "as known: api"),
        ("3/3", FAILS.replace("test_known", "test_new"), 1, "as known: api"),
    ],
)
def test_a_part_of_a_day_counts_with_the_known_failures_it_has(
    tmp_path: Path, part: str, known: str, code: int, why: str
) -> None:
    record = tmp_path / "said.json"
    settings = {"PART": part, "PART_RECORD": str(record)}
    # Each process looks at the clocks once it has a database, and here every test asks for it.
    files = {"test_known": known.replace("(copied):", "(copied, engine):")}
    files["test_right"] = RIGHT.replace("()", "(engine)")
    ended, said = _small(tmp_path, SATURDAY, files, ["-n", "2"], **settings)
    assert ended == code and why in said, said
    written = json.loads(record.read_text())
    assert written["kind"] == SATURDAY and "left out" not in said, said
    assert "are gone" not in said, said
    if not code:  # what failed as known counts as run
        assert sorted(written["ran"]) == written["knew"][0][int(part[0]) - 1 :: 3]
        # Without workers and without a record the part still knows which tests are another's.
        (bare := tmp_path / "bare").mkdir()
        ended, said = _small(bare, SATURDAY, files, [], PART=part)
        assert ended == 0 and why in said, said


def test_the_workflow_runs_every_day_there_is() -> None:
    workflow = (ROOT / ".github/workflows/ci.yml").read_text()
    (job,) = re.findall(r"^  another-day:\n(?:(?:    .*)?\n)+", workflow, re.MULTILINE)
    days = re.findall(r'^          - day: (.+)\n            moment: "(.+)"$', job, re.MULTILINE)
    assert [moment for _, moment in days] == list(DAYS) == list(LAST_JOB["DAYS"])
    # No moment stands anywhere else in the job.
    assert re.findall(r'^ +moment: "(.+)"$', job, re.MULTILINE) == list(DAYS)
    # Every day in every part: GitHub multiplies the two lines, and adds its moment to each day.
    assert re.findall(r"^        (\w+): \[(.+)\]$", job, re.MULTILINE) == [
        ("day", ", ".join(day for day, _ in days)),
        ("part", "1/3, 2/3, 3/3"),
    ]
    assert "\n      - run: bash scripts/ci/another-day.sh ${{ matrix.moment }}\n" in job
    # What could leave a day out, or make a red run green.
    loose = re.findall(r"^[ -]+((?:if|exclude|continue-on-error):.*)$", job, re.MULTILINE)
    assert loose == ["if: github.event_name == 'pull_request'"]


SERVER = "postgresql://workbench:workbench@localhost:5432"
# As a shell has them that has read a workspace's .env, or that a run of some tests was typed in.
WORKSPACE = {
    "DATABASE_URL": "postgresql+psycopg://workbench:workbench@localhost:5432/uw_mine_dev",
    "TEST_DATABASE_URL": "postgresql+psycopg://workbench:workbench@localhost:5432/uw_mine_test",
    "PGDATABASE": "uw_mine_dev",
    "PGSERVICE": "uw_mine_dev",
    "PGTZ": "America/New_York",
    "PYTEST_ADDOPTS": "--deselect one",
    "SEND_AGAIN": "1",
    "CLOSER_LOOK": "write",
}


# What the server lists: what a stopped run left, and databases that only look like it.
LEFT = [f"mine_another_day{copy}" for copy in ("", "_seeded", "_gw0", "_gw0_seeded", "_gw11")]
OTHERS = ["uw_mine_dev", "mine_another_day_old", "not_mine_another_day", "mine_another_day_gw"]
# They write down what they are called with and the settings they see. psql answers when it is
# asked for databases, date says when the run starts, and uv ends as it is told to.
STAND_INS = {
    "psql": """last=${!#}; case "$last" in *pg_database*) last=${last##*~ \\'}
  printf '%s\\n' $LISTED | grep -E "${last%\\'}" ;; esac; exit 0""",
    "uv": "exit $UV_ENDS",
    "date": "echo $STARTED",
}


def _script(
    folder: Path, address: str = "", moment: str = LAST, root: Path = ROOT, **told: str
) -> tuple[int, str]:
    """Its exit code and what it called: psql, uv and date are stand-ins."""
    called = folder / "called"
    called.write_text("")
    says = "$TEST_DATABASE_URL ${PGTZ-} ${PGDATABASE-}${PGSERVICE-}${PYTEST_ADDOPTS-}"
    for program, does in STAND_INS.items():
        said = f"{program} $* | {says}${{SEND_AGAIN-}}${{CLOSER_LOOK-}}|"
        (folder / program).write_text(f'#!/bin/bash\necho "{said}" >> "{called}"\n{does}\n')
        (folder / program).chmod(0o755)
    env = {**os.environ, **WORKSPACE, "PATH": f"{folder}:{os.environ['PATH']}"}
    env |= {"LISTED": "", "UV_ENDS": "0", "STARTED": "1782000000"}
    env |= {"ANOTHER_DAY_DATABASE_URL": address, **told}
    done = subprocess.run(
        ["bash", str(root / "scripts/ci/another-day.sh"), moment],
        env=env,
        capture_output=True,
        timeout=60,
    )
    return done.returncode, called.read_text()


@pytest.mark.parametrize(
    "address",
    [
        f"{SERVER}/workbench",
        f"{SERVER}/workbench_test",
        f"{SERVER}/postgres",
        f"{SERVER}/x_another_day?dbname=workbench",
        f"{SERVER}/",
        f"{SERVER}/x_another_day_old",
        f"{SERVER}/another_day",
        SERVER,
        WORKSPACE["DATABASE_URL"],
    ],
)
def test_the_script_refuses_any_other_database_before_it_calls_anything(
    tmp_path: Path, address: str
) -> None:
    assert _script(tmp_path, address) == (2, "")


def test_the_script_makes_a_database_with_its_own_ending(tmp_path: Path) -> None:
    code, called = _script(tmp_path, f"{SERVER}/mine_another_day")
    assert code == 0 and "create database mine_another_day" in called, called
    # Nor does uv read a file of settings after the script has cleared them.
    assert "uv run --no-env-file pytest -p another_day" in called, called
    # The clock is moved there, and the tests run there and in UTC, whatever else the shell names.
    moved = [line for line in called.splitlines() if "function pg_catalog.now()" in line]
    assert [line.split(" -c ")[0] for line in moved] == [f"psql -Xq {SERVER}/mine_another_day"]
    (tests,) = [line for line in called.splitlines() if line.startswith("uv ")]
    assert tests.endswith("@localhost:5432/mine_another_day UTC |"), called
    assert "uw_mine_dev" not in called and "--deselect" not in called, called


@pytest.mark.parametrize("ends", ["0", "1", "137"])
def test_the_script_drops_its_own_before_and_after_and_no_other(tmp_path: Path, ends: str) -> None:
    listed = " ".join(OTHERS + LEFT)
    code, called = _script(tmp_path, f"{SERVER}/mine_another_day", LISTED=listed, UV_ENDS=ends)
    assert code == int(ends), called
    steps = re.findall(
        r'(drop) database if exists "(.+)" with|(create) database|^(uv) ', called, re.M
    )
    dropped = [("drop", name, "", "") for name in LEFT]
    assert steps == [*dropped, ("", "", "create", ""), ("", "", "", "uv"), *dropped], called


def test_the_script_has_a_name_for_each_checkout_and_moment(tmp_path: Path) -> None:
    """Both days side by side, or one in two checkouts, and each finds again what it left."""
    other = tmp_path / "other"
    (other / "scripts/ci").mkdir(parents=True)
    shutil.copy(ROOT / "scripts/ci/another-day.sh", other / "scripts/ci")
    runs = [(moment, root) for moment in (SATURDAY, LAST) for root in (ROOT, other)] * 2
    names = []
    for moment, root in runs:
        code, called = _script(tmp_path, moment=moment, root=root)
        assert code == 0, called
        names += re.findall(r"create database (\w+_another_day) \|", called)
    assert names[:4] == names[4:] and len(set(names)) == 4, names


@pytest.mark.parametrize("zone", ["America/New_York", "UTC"])
@pytest.mark.parametrize("moment", [SATURDAY, LAST])
def test_the_clock_is_moved_by_seconds_and_not_by_days(
    tmp_path: Path, moment: str, zone: str
) -> None:
    """A day in which the clocks change does not have 24 hours. The runs start 100, 200 and 300
    days before the moment. So whatever the real date is, one of them moves the clock from
    summer into winter or back."""
    server = make_url(os.environ["DATABASE_URL"]).set(database="postgres")
    with create_engine(server, poolclass=NullPool).connect() as connection:
        connection.execute(text(f"set timezone to '{zone}'"))
        for days in (100, 200, 300):
            ahead = timedelta(days=days)
            started = f"{(_at(moment) - ahead).timestamp():.0f}"
            _, called = _script(tmp_path, f"{SERVER}/mine_another_day", moment, STARTED=started)
            (body,) = re.findall(r"function pg_catalog\.now\(\).+?\$\$(.+?)\$\$", called, re.S)
            real, moved = connection.execute(
                text(f"select transaction_timestamp(), ({body})")
            ).one()
            assert moved.astimezone(UTC) - real.astimezone(UTC) == ahead, (started, body)
