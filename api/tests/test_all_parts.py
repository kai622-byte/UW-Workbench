"""The last job of a run (scripts/ci/all_parts.py) and the division of the tests (parts.py): each
way in which a run may look green and was not whole, planted once."""

from __future__ import annotations

import json
import os
import re
import runpy
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import parts
import pytest

ROOT = Path(__file__).parents[2]
LAST = runpy.run_path(str(ROOT / "scripts/ci/all_parts.py"))
WORKFLOW = (ROOT / ".github/workflows/ci.yml").read_text()
CONTRACT = "api/tests/test_web_contract.py::test_w"
NAMES = ["a.py::test_1", "a.py::test_2", "b.py::test_3"]


SATURDAY, YEAR_END = LAST["DAYS"]


def _whole() -> dict[str, dict[str, Any]]:
    """Each kind of run in two parts."""
    kinds = {"tests": "tests", "day-0": SATURDAY, "day-1": YEAR_END, "closer-look": "closer-look"}
    return {
        f"{file}-{n}": {"kind": kind, "part": [n + 1, 2], "knew": [names], "ran": names[n::2]}
        for file, kind in kinds.items()
        for names in [NAMES if kind == "closer-look" else [*NAMES, CONTRACT]]
        for n in (0, 1)
    }


def _last(found: dict[str, dict[str, Any]], event: str = "pull_request") -> str:
    return ". ".join(LAST["tests"](list(found.values()), event))


def test_parts_of_one_whole_are_green() -> None:
    found = _whole()
    assert _last(found) == ""
    after = {name: part for name, part in found.items() if part["kind"] not in LAST["DAYS"]}
    assert _last(after, "push") == ""
    assert _last(after) == ". ".join(f"{d}: of its parts only [] left word" for d in LAST["DAYS"])
    # A kind that left no word at all is the one said to have left none, after a merge too.
    for event, run in (("pull_request", found), ("push", after)):
        for kind in {part["kind"] for part in run.values()}:
            rest = [part for part in run.values() if part["kind"] != kind]
            said = [why for why in LAST["tests"](rest, event) if why.endswith("left word")]
            assert said == [f"{kind}: of its parts only [] left word"]


@pytest.mark.parametrize(
    ("part", "change", "why"),
    [
        *[(p, None, "left word") for p in _whole()],
        ("closer-look-1", {"part": [1, 2]}, "left word"),
        # The day of one job given to the other, and a closer look that sent nothing again.
        ("day-1-1", {"kind": SATURDAY}, "2026-12-31T20:30: of its parts only [[1, 2]] left word"),
        ("closer-look-1", {"kind": "tests"}, "closer-look: of its parts only [[1, 2]] left word"),
        # A file that no part runs, one that two parts run, and a test lost in a part that is green.
        ("closer-look-1", {"ran": []}, "1 tests ran in no part or twice, as a.py::test_2"),
        ("tests-1", {"ran": NAMES[:2]}, "2 tests ran in no part or twice, as a.py::test_1"),
        ("day-0-0", {"ran": NAMES[:1]}, "1 tests ran in no part or twice, as b.py::test_3"),
        ("day-1-1", {"knew": [NAMES[:2]]}, "did not know of the same tests"),
        # One that ran twice while none is missing.
        (
            "closer-look-1",
            {"ran": NAMES[:2]},
            "closer-look: 1 tests ran in no part or twice, as a.py::test_1",
        ),
        ("closer-look-1", {"knew": [NAMES[:2]]}, "closer-look: the parts did not know of the same"),
    ],
)
def test_a_part_that_is_missing_or_ran_less_is_red(
    part: str, change: dict[str, Any] | None, why: str
) -> None:
    found = _whole()
    if change is None:
        del found[part]
    else:
        found[part] |= change
    assert why in _last(found)


@pytest.mark.parametrize(
    ("kind", "names", "event", "named"),
    [
        # One kind at a time has other tests than it should, and the last job names it.
        ("closer-look", NAMES[:2], "push", ["closer-look"]),
        (SATURDAY, [*NAMES[:2], CONTRACT], "pull_request", [SATURDAY]),
        # Only the closer look may be without the web contract file.
        (YEAR_END, NAMES, "pull_request", [YEAR_END]),
        # The ordinary run is what the others are held against.
        ("tests", [*NAMES, "c.py::t"], "push", ["closer-look"]),
        ("tests", [], "push", ["tests"]),
    ],
)
def test_every_kind_has_the_tests_of_the_ordinary_run(
    kind: str, names: list[str], event: str, named: list[str]
) -> None:
    found = [p for p in _whole().values() if event != "push" or p["kind"] not in LAST["DAYS"]]
    for part in found:
        if part["kind"] == kind:
            part |= {"knew": [names], "ran": names[part["part"][0] - 1 :: 2]}
    said = [f"{k}: it did not have the tests of the ordinary run" for k in named]
    assert LAST["tests"](found, event) == said


@pytest.mark.parametrize("text", ["", '{"kind": "tests", "part": [1, 2], "kn', "{}"])
def test_a_part_that_wrote_half_is_red(text: str, tmp_path: Path) -> None:
    def last_job() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-I", str(ROOT / "scripts/ci/all_parts.py"), str(tmp_path)],
            env={"RESULTS": '{"api": {"result": "success"}}', "GITHUB_EVENT_NAME": "push"},
            capture_output=True,
            text=True,
        )

    for name, part in _whole().items():
        if part["kind"] not in LAST["DAYS"]:
            (tmp_path / f"{name}.json").write_text(json.dumps(part))
    done = last_job()
    assert done.returncode == 0 and "ended well" in done.stdout, done.stdout + done.stderr
    (tmp_path / "half.json").write_text(text)
    done = last_job()
    assert done.returncode == 1 and "ended well" not in done.stdout, done.stdout


@pytest.mark.parametrize("ended", ["failure", "cancelled", "skipped", ""])
def test_a_job_that_did_not_succeed_is_red(ended: str) -> None:
    results = {"api": {"result": "success"}, "web": {"result": ended}}
    assert LAST["jobs"](results, "pull_request") == [f"web: {ended}"]


def test_the_two_other_days_run_before_a_merge_and_not_after_it() -> None:
    skipped, ran = ({"another-day": {"result": r}} for r in ("skipped", "success"))
    assert LAST["jobs"](skipped, "push") == LAST["jobs"](ran, "pull_request") == []
    assert LAST["jobs"](skipped, "pull_request") and LAST["jobs"](ran, "push")
    assert LAST["jobs"]({}, "push")


def _jobs() -> dict[str, str]:
    """The workflow's jobs by name, each with its lines."""
    listed = WORKFLOW.split("\njobs:\n")[1]
    jobs = dict(re.findall(r"^  ([\w-]+):\n((?:(?:    .*)?\n)+)", listed, re.M))
    # A line at the depth of the jobs that is no comment begins one, however it is written.
    assert re.findall(r"^  (?![ #])(.+)$", listed, re.M) == [f"{name}:" for name in jobs]
    return jobs


def test_the_last_job_needs_every_other_one_and_always_runs() -> None:
    jobs = _jobs()
    last = jobs.pop("all-checks")
    del jobs["every-branch"]  # by hand alone, and then nothing else runs
    [needs] = re.findall(r"^    needs: \[(.+)\]$", last, re.M)
    assert sorted(needs.split(", ")) == sorted(jobs)
    assert re.findall(r"^    if: (.+)$", last, re.M) == [
        "always() && github.event_name != 'workflow_dispatch'"
    ]
    assert "RESULTS: ${{ toJSON(needs) }}" in last
    assert "continue-on-error" not in WORKFLOW


@pytest.mark.parametrize("kind", ["tests", "closer-look"])
@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_every_test_is_in_one_part_one_of_a_new_file_too(
    count: int, kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {f"{path.relative_to(ROOT)}" for path in (ROOT / "api/tests").rglob("test_*.py")}
    names = [
        f"{f}::test_{n}" for f in sorted(files | {"api/tests/test_a_new_one.py"}) for n in "123"
    ]
    monkeypatch.setattr(parts, "AGAIN", kind == "closer-look")
    dealt = []
    for part in range(1, count + 1):
        monkeypatch.setenv("PART", f"{part}/{count}")
        dealt.append(parts.own(names))
    assert len(dealt) == count and all(dealt)
    assert sorted(name for part in dealt for name in part) == sorted(names)
    if kind == "tests":
        return
    # A file is taken apart only if it is long: which test comes first in it decides what the
    # closer look sends again.
    apart = {f for f in files if sum(any(n.startswith(f + "::") for n in d) for d in dealt) > 1}
    assert {Path(f).name for f in apart} <= {f for f, s in parts.HEAVY.items() if s > parts.LONG}


def test_the_files_left_whole_keep_the_order_of_the_undivided_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """In one piece xdist hands out whole files by their number of tests, most first, ties as
    collected, and that order decides in which situation the closer look sends a request again.
    The real files, each counted by its test functions; only a file taken apart goes in front."""
    defined = re.compile(r"^\s*(?:async )?def test_", re.M)
    tests = {
        f"{path.relative_to(ROOT)}": len(defined.findall(path.read_text()))
        for folder in ("api/tests", "synth/tests", "evals/tests")
        for path in sorted((ROOT / folder).rglob("test_*.py"))
    }
    collected = [
        SimpleNamespace(nodeid=f"{file}::test_{n}", path=ROOT / file)
        for file, count in tests.items()
        for n in range(count)
    ]
    hook = SimpleNamespace(pytest_deselected=lambda items: None)
    monkeypatch.setattr(parts, "AGAIN", True)
    orders = []
    for part in range(1, 5):
        monkeypatch.setenv("PART", f"{part}/4")
        items: list[Any] = list(collected)
        parts.pytest_collection_modifyitems(
            SimpleNamespace(stash=pytest.Stash(), hook=hook),  # type: ignore[arg-type]
            items,
        )
        orders.append(list(dict.fromkeys(item.nodeid.split("::")[0] for item in items)))
    apart = {file for file, n in Counter(f for order in orders for f in order).items() if n > 1}
    for order in orders:
        whole = [file for file in tests if file in order and file not in apart]
        whole.sort(key=lambda file: -tests[file])
        assert order[-len(whole) :] == whole


def test_only_three_files_are_taken_apart_and_xdist_keeps_the_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A file above LONG is dealt out test by test and goes first, which changes the requests the
    closer look sends again. Before naming another here, compare which are still tried."""
    above = {name for name, seconds in parts.HEAVY.items() if seconds > parts.LONG}
    assert above == {"test_who_may_do_what.py", "test_portfolio_exposure.py", "test_closer_look.py"}
    monkeypatch.setenv("PART", "1/4")
    config: Any = SimpleNamespace(option=SimpleNamespace(loadscopereorder=True))
    parts.pytest_configure(config)
    assert config.option.loadscopereorder is False


@pytest.mark.parametrize("part", ["0/4", "5/4", "four", ""])
def test_a_part_that_there_is_not_is_refused(part: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PART", part)
    with pytest.raises((pytest.UsageError, ValueError)):
        parts.which()


OURS = ("PYTEST", "TESTS_", "PART", "SEND_AGAIN", "CLOSER_LOOK", "GITHUB_ACTIONS")


def _part(folder: Path, part: str, workers: str, again: bool = False) -> dict[str, Any]:
    """What a part of the tests in `folder` wrote down; `again`: a part of the closer look."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(OURS)}
    env |= {"PYTHONPATH": str(Path(__file__).parent), "PART": part, "PART_RECORD": "said.json"}
    env |= {"SEND_AGAIN": "1"} if again else {}
    cmd = [sys.executable, "-m", "pytest", "-p", "closer_look", "-p", "parts", "-n", workers, "-q"]
    done = subprocess.run(cmd, cwd=folder, env=env, capture_output=True, text=True)
    # These tests make no request, and a run that sends again is red for that.
    assert done.returncode == int(again), done.stdout + done.stderr
    assert not again or "hardly a request was sent again" in done.stdout, done.stdout
    said: dict[str, Any] = json.loads((folder / "said.json").read_text())
    return said


@pytest.mark.parametrize("workers", ["0", "2"])
def test_each_part_writes_down_what_it_knew_of_and_what_truly_ran(
    workers: str, tmp_path: Path
) -> None:
    small = (
        "import pytest\n\ndef test_runs(): pass\n\n@pytest.mark.skip\ndef test_does_not(): 0/0\n"
        "\n@pytest.mark.xfail\ndef test_fails_as_expected(): 0/0\n"
    )
    for name in ("test_one.py", "test_two.py"):
        (tmp_path / name).write_text(small)
    ran = []
    for part in ("1/2", "2/2"):
        said = _part(tmp_path, part, workers)
        assert said["part"] == [int(n) for n in part.split("/")]
        assert said["kind"] == "tests"
        assert [len(names) for names in said["knew"]] == [6]
        ran += said["ran"]
    assert sorted(ran) == ["test_one.py::test_runs", "test_two.py::test_runs"]


@pytest.mark.parametrize("workers", ["0", "2"])
def test_a_file_skipped_as_a_whole_is_red(workers: str, tmp_path: Path) -> None:
    for name in ("test_one.py", "test_two.py"):
        (tmp_path / name).write_text("def test_runs(): pass\n")
    skipped = tmp_path / "test_gone.py"

    def last_job() -> list[list[str]]:
        """What the last job says with the ordinary run undivided, and in two parts."""
        look = [_part(tmp_path, part, workers, again=True) for part in ("1/2", "2/2")]
        return [
            LAST["tests"]([_part(tmp_path, part, workers) for part in ordinary] + look, "push")
            for ordinary in (["1/1"], ["1/2", "2/2"])
        ]

    # What another part runs was not skipped.
    assert last_job() == [[], []]
    skipped.write_text("import pytest\npytest.importorskip('no_such_module')\n")
    said = last_job()
    for why in said:
        assert [line.split(":")[0] for line in why] == ["tests", "closer-look"], said
        assert all(line.endswith("as test_gone.py") for line in why), said


def test_each_job_with_a_part_leaves_its_word() -> None:
    """What a part cannot say by itself, the last job says: so none runs without a record."""
    divided = [name for name, lines in _jobs().items() if re.search(r"\bPART[:=]", lines)]
    assert divided == ["api", "closer-look", "another-day"]
    assert not re.search(r"\bPART[:=]", WORKFLOW.split("\njobs:\n")[0])
    for name in divided:
        assert _jobs()[name].count("PART: ${{ matrix.part }}") == 1
        assert _jobs()[name].count("PART_RECORD: ${{ runner.temp }}/") == 1
        assert _jobs()[name].count("name: part-") == 1


PAGE = """from sqlalchemy import Column, Integer, MetaData, Table, create_engine, select
from sqlalchemy.orm import Session
row = Table("row", MetaData(), Column("id", Integer), Column("organisation_id", Integer))
def page(first):
    engine = create_engine("sqlite://")
    row.metadata.create_all(engine)
    with Session(engine) as db:
        if first:
            db.execute(select(row.c.id)).all()
        else:
            db.execute(select(row.c.id, row.c.organisation_id)).all()
"""
FIRST, SECOND = "tests/test_page.py::test_first", "tests/test_page.py::test_second"


class Divided:
    """A small set of tests of its own with one page. Two of its tests each reach another line of
    it, and stand so that they fall into different parts."""

    def __init__(self, folder: Path, second: str = "page(False)") -> None:
        self.folder = folder
        shutil.copytree(
            Path(__file__).parent / "closer_look",
            folder / "closer_look",
            ignore=lambda *_: ["test_closer_look.py", "__pycache__"],
        )
        self.list = folder / "closer_look" / "old_places.txt"
        self.everywhere = folder / "closer_look" / "in_every_part.txt"
        self.list.write_text("")
        self.everywhere.write_text("")
        (folder / "pytest.ini").write_text("[pytest]\ntestpaths = tests\n")
        for name in ("app", "tests"):
            (folder / name).mkdir()
        (folder / "app" / "__init__.py").touch()
        (folder / "app" / "page.py").write_text(PAGE)
        self.second(second)

    def second(self, does: str) -> None:
        (self.folder / "tests" / "test_page.py").write_text(
            "from app.page import page\n"
            f"def test_first(): page(True)\ndef test_second(): {does}\ndef test_third(): pass\n"
        )

    def run(self, *some: str, **settings: str) -> tuple[int, str]:
        env = {k: v for k, v in os.environ.items() if not k.startswith(OURS)}
        env["PYTHONPATH"] = os.pathsep.join([str(self.folder), str(Path(__file__).parent)])
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "-p", "closer_look", "-p", "parts", *some],
            cwd=self.folder,
            env=env | settings,
            capture_output=True,
            text=True,
            timeout=120,
        )
        return done.returncode, done.stdout + done.stderr


@pytest.fixture
def divided(tmp_path: Path) -> Divided:
    return Divided(tmp_path)


def test_a_new_line_in_a_listed_place_is_red_in_the_part_that_reaches_it(divided: Divided) -> None:
    """The place has one line on the list, and no test reaches both lines. Without the tests of
    in_every_part.txt the second part would take the new line for the old one."""
    divided.second("pass")
    assert divided.run(CLOSER_LOOK="write")[0] == 0
    assert divided.everywhere.read_text() == f"{FIRST}\n"
    divided.second("page(False)")
    ended = {
        part: divided.run("-n", "2", PART=part, GITHUB_ACTIONS="true")
        for part in ("1/3", "2/3", "3/3")
    }
    assert [code for code, _ in ended.values()] == [0, 1, 0], ended
    assert "1 new. This log does not say where." in ended["2/3"][1], ended
    assert "page.py" not in ended["2/3"][1], ended
    # Without the first test in it, this part knows of one line, as the list does.
    divided.everywhere.write_text("")
    assert f"places it misses:\n{SECOND}\n" in divided.run(PART="2/3")[1]


def test_a_part_says_what_an_undivided_run_says_of_the_list(divided: Divided) -> None:
    assert divided.run(CLOSER_LOOK="write")[0] == 0
    assert divided.list.read_text().count("look") == 2
    assert divided.everywhere.read_text() == f"{FIRST}\n{SECOND}\n"
    runs: list[dict[str, str]] = [
        {},
        {"PART": "1/1"},
        {"PART": "1/3"},
        {"PART": "2/3"},
        {"PART": "3/3"},
    ]
    for settings in runs:
        ended, said = divided.run(**settings)
        assert ended == 0 and "closer look:" not in said, said
    # A test of the file reaches its line no longer, and another one does: red until written anew.
    missing = divided.everywhere.read_text().replace(f"{SECOND}\n", "")
    divided.everywhere.write_text(missing)
    for settings in ({}, {"PART": "2/3"}):
        ended, said = divided.run(**settings)
        assert ended == 1 and f"places it misses:\n{SECOND}\n" in said, said
    assert divided.run(PART="1/3")[0] == 1
    # A run of some tests is no part, and says nothing about the file.
    assert divided.run(SECOND)[0] == 0
    # A name in it that no test has any more: red in every part, which says so.
    divided.everywhere.write_text(f"{FIRST}\n{SECOND}_renamed\n")
    for settings in runs:
        ended, said = divided.run(**settings)
        assert ended == 1 and f"no test any more:\n{SECOND}_renamed\n" in said, said
    divided.everywhere.write_text(f"{FIRST}\n{SECOND}\n")
    # And nobody reaches it.
    divided.second("pass")
    for settings in runs:
        ended, said = divided.run(**settings)
        assert ended == 1 and "1 on the list are gone" in said, said


def test_a_part_never_writes_the_list(divided: Divided) -> None:
    assert divided.run(CLOSER_LOOK="write")[0] == 0
    before = divided.list.read_text(), divided.everywhere.read_text()
    divided.second("pass")
    ended, said = divided.run(PART="1/3", CLOSER_LOOK="write")
    assert ended == 1 and "Not written: it was a run of some tests" in said, said
    assert (divided.list.read_text(), divided.everywhere.read_text()) == before
    # An undivided one takes out the test that reaches nothing any more.
    assert divided.run(CLOSER_LOOK="write")[0] == 0
    assert divided.everywhere.read_text() == f"{FIRST}\n"
    # What is reached before the first test, as by the seed, is on the list and asked of no test.
    divided.second("pass\npage(False)")
    assert divided.run(CLOSER_LOOK="write")[0] == 0
    assert divided.list.read_text().count("look") == 2
    assert divided.everywhere.read_text() == f"{FIRST}\n"
    assert divided.run(PART="2/3")[0] == 0


def test_what_every_part_runs_counts_once(divided: Divided) -> None:
    divided.everywhere.write_text(f"{FIRST}\n{SECOND}\n")
    ran = []
    for part in ("1/3", "2/3", "3/3"):
        _, said = divided.run("-n", "2", PART=part, PART_RECORD="said.json")
        assert f"{3 if part == '3/3' else 2} passed" in said, said
        written = (divided.folder / "said.json").read_text()
        assert "page.py" not in written.replace("tests/test_page.py", ""), "it names no place"
        ran += json.loads(written)["ran"]
    assert sorted(ran) == [FIRST, SECOND, "tests/test_page.py::test_third"]
