"""The last job of a run: did every other job run and end well, and were the parts of a divided
one parts of one whole?

    RESULTS='{"api": {"result": "success"}}' python3 -I scripts/ci/all_parts.py <folder>

The folder holds what each part of the tests wrote (api/tests/parts.py): the tests it knew of,
and those that it ran to their end.
"""

import json
import os
import sys
from collections import Counter
from pathlib import Path

# Before a merge alone, as of these moments (api/tests/another_day.py).
DAYS = ("2026-12-19T20:30", "2026-12-31T20:30")
# What is divided, and the one file that a kind leaves out (.github/workflows/ci.yml says why).
KINDS = {"tests": "", "closer-look": "api/tests/test_web_contract.py", **dict.fromkeys(DAYS, "")}


def jobs(results: dict, event: str) -> list[str]:
    """A job that was skipped, was cancelled or never started did not end well. The two other
    days run before a merge alone, and after it have to be skipped."""
    said = [] if results else ["no job said how it ended"]
    for name, job in results.items():
        wanted = "skipped" if name == "another-day" and event == "push" else "success"
        if job["result"] != wanted:
            said.append(f"{name}: {job['result']}")
    return said


def tests(found: list[dict], event: str) -> list[str]:
    said, whole = [], set()
    for kind, without in KINDS.items():
        if kind in DAYS and event == "push":
            continue
        parts = [part for part in found if part["kind"] == kind]
        numbers = sorted(part["part"] for part in parts)
        if not parts or numbers != [[n, len(parts)] for n in range(1, numbers[0][1] + 1)]:
            said.append(f"{kind}: of its parts only {numbers} left word")
            continue
        knew = {tuple(names) for part in parts for names in part["knew"]}
        if len(knew) != 1:
            said.append(f"{kind}: the parts did not know of the same tests")
            continue
        [names] = knew
        whole = whole or set(names)
        ran = Counter(name for part in parts for name in part["ran"])
        if wrong := sorted((Counter(names) - ran) + (ran - Counter(names))):
            said.append(f"{kind}: {len(wrong)} tests ran in no part or twice, as {wrong[0]}")
        if not names or set(names) != {n for n in whole if n.split("::")[0] != without}:
            said.append(f"{kind}: it did not have the tests of the ordinary run")
        print(f"{kind}: {sum(ran.values())} tests in {len(parts)} parts")
    return said


def main() -> None:
    found = [json.loads(f.read_text()) for f in sorted(Path(sys.argv[1]).glob("*.json"))]
    event = os.environ["GITHUB_EVENT_NAME"]
    if said := jobs(json.loads(os.environ["RESULTS"]), event) + tests(found, event):
        sys.exit("Not green: " + ". ".join(said) + ".")
    print("Every job ran and ended well.")


if __name__ == "__main__":
    main()
