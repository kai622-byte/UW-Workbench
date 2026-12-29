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


def _whole() -> dict[str, dict[str, Any]]:
    """The ordinary run in one part, and the closer look in two."""
    return {
        "tests-0": {"part": [1, 1], "knew": [[*NAMES, CONTRACT]], "ran": [*NAMES, CONTRACT]},
        "closer-look-0": {"part": [1, 2], "knew": [NAMES], "ran": NAMES[:2]},
        "closer-look-1": {"part": [2, 2], "knew": [NAMES], "ran": NAMES[2:]},
    }


def test_parts_of_one_whole_are_green() -> None:
    assert LAST["tests"](_whole()) == []


@pytest.mark.parametrize(
    ("part", "change", "why"),
    [
        *[(p, None, "left word") for p in _whole()],
        ("closer-look-1", {"part": [1, 2]}, "left word"),
        # A file that no part runs, one that two parts run, and a test lost in a part that is green.
        ("closer-look-1", {"ran": []}, "1 tests ran in no part or twice, as b.py::test_3"),
        ("closer-look-1", {"ran": NAMES[1:]}, "1 tests ran in no part or twice, as a.py::test_2"),
        ("closer-look-0", {"ran": NAMES[:1]}, "1 tests ran in no part or twice, as a.py::test_2"),
        ("closer-look-1", {"knew": [NAMES[:2]]}, "did not know of the same tests"),
        ("tests-0", {"knew": [[*NAMES, "c.py::t"]], "ran": [*NAMES, "c.py::t"]}, "ordinary run"),
        ("tests-0", {"knew": [[]], "ran": []}, "ordinary run"),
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
    assert why in ". ".join(LAST["tests"](found))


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


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_every_test_is_in_one_part_one_of_a_new_file_too(count: int) -> None:
    files = {f"{path.relative_to(ROOT)}" for path in (ROOT / "api/tests").rglob("test_*.py")}
    names = [
        f"{f}::test_{n}" for f in sorted(files | {"api/tests/test_a_new_one.py"}) for n in "123"
    ]
    dealt = parts.deal(names, count)
    assert len(dealt) == count and all(dealt)
    assert sorted(name for part in dealt for name in part) == sorted(names)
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


@pytest.mark.parametrize("part", ["0/4", "5/4", "four", ""])
def test_a_part_that_there_is_not_is_refused(part: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PART", part)
    with pytest.raises((pytest.UsageError, ValueError)):
        parts.which()


def _part(folder: Path, part: str, workers: str) -> dict[str, Any]:
    """What a part of the tests in `folder` wrote down."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST")}
    env |= {"PYTHONPATH": str(Path(__file__).parent), "PART": part, "PART_RECORD": "said.json"}
    cmd = [sys.executable, "-m", "pytest", "-p", "parts", "-n", workers, "-q"]
    done = subprocess.run(cmd, cwd=folder, env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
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
        assert [len(names) for names in said["knew"]] == [6]
        ran += said["ran"]
    assert sorted(ran) == ["test_one.py::test_runs", "test_two.py::test_runs"]


@pytest.mark.parametrize("workers", ["0", "2"])
def test_a_file_skipped_as_a_whole_is_red(workers: str, tmp_path: Path) -> None:
    for name in ("test_one.py", "test_two.py"):
        (tmp_path / name).write_text("def test_runs(): pass\n")
    skipped = tmp_path / "test_gone.py"

    def last_job() -> list[str]:
        parts_of = {"tests-0": "1/1", "closer-look-0": "1/2", "closer-look-1": "2/2"}
        said: list[str] = LAST["tests"](
            {n: _part(tmp_path, p, workers) for n, p in parts_of.items()}
        )
        return said

    # What another part runs was not skipped.
    assert last_job() == []
    skipped.write_text("import pytest\npytest.importorskip('no_such_module')\n")
    said = last_job()
    assert len(said) == 2 and all(why.endswith("as test_gone.py") for why in said), said


def test_only_a_part_may_leave_a_gone_place_unsaid(tmp_path: Path) -> None:
    """The closer look calls a place on its list gone only after a run of every test. The
    undivided ordinary run is one, and it is the run GitHub does. A part is not."""
    assert [name for name, lines in _jobs().items() if re.search(r"\bPART[:=]", lines)] == [
        "closer-look"
    ]
    assert not re.search(r"\bPART[:=]", WORKFLOW.split("\njobs:\n")[0])
    shutil.copytree(
        Path(__file__).parent / "closer_look",
        tmp_path / "closer_look",
        ignore=lambda *_: ["test_closer_look.py", "__pycache__"],
    )
    listed = tmp_path / "closer_look" / "old_places.txt"
    listed.write_text(f"look {'0' * 16}\n")
    (tmp_path / "pytest.ini").write_text("[pytest]\ntestpaths = tests\n")
    (tmp_path / "tests").mkdir()
    for name in ("test_one.py", "test_two.py"):
        (tmp_path / "tests" / name).write_text("def test_runs(): pass\n")
    ours = ("PYTEST", "TESTS_", "PART", "SEND_AGAIN", "CLOSER_LOOK", "GITHUB_ACTIONS")
    env = {k: v for k, v in os.environ.items() if not k.startswith(ours)}
    env["PYTHONPATH"] = os.pathsep.join([str(tmp_path), str(Path(__file__).parent)])

    def run(**settings: str) -> tuple[int, str]:
        cmd = [sys.executable, "-m", "pytest", "-p", "closer_look", "-p", "parts", "-n", "2"]
        done = subprocess.run(
            cmd, cwd=tmp_path, env=env | settings, capture_output=True, text=True, timeout=120
        )
        return done.returncode, done.stdout + done.stderr

    for undivided in (run(), run(PART="1/1")):
        assert undivided[0] == 1 and "1 on the list are gone" in undivided[1], undivided[1]
    for part in ("1/2", "2/2"):
        ended, said = run(PART=part)
        assert ended == 0 and "are gone" not in said, said
    # And a part never writes the list anew from the places it reached.
    ended, said = run(PART="1/2", CLOSER_LOOK="write")
    assert "Not written: it was a run of some tests" in said, said
    assert listed.read_text() == f"look {'0' * 16}\n"
