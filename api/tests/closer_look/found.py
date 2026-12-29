"""What the closer look found in this run, one entry per place."""

from __future__ import annotations

import hashlib
import os
import sys
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy.orm import Session

BY_ID = {Session.get.__code__, Session.get_one.__code__}


@dataclass(frozen=True)
class Found:
    rule: str
    where: str  # the function and the table, or the route and the field
    at: str  # the line of the application, or the route
    say: str


FOUND: dict[tuple[str, str, str], Found] = {}
REACHED: dict[str, set[tuple[str, str, str]]] = {}  # by each test


def keep(found: Found) -> None:
    FOUND.setdefault((found.rule, found.where, found.at), found)


def fingerprints(found: Iterable[Found]) -> dict[str, list[Found]]:
    """One for each line that a rule names in a function: the first, the second and so on, so
    the function may move and get new lines, and one more query in it is a new place. Which of
    its lines is the new one is not known, so each fingerprint comes with all of them."""
    places: dict[str, list[Found]] = {}
    for f in sorted(found, key=lambda f: (f.rule, f.where, f.at)):
        places.setdefault(f"{f.rule} {f.where}", []).append(f)
    return {
        hashlib.sha256(f"{place} {n}".encode()).hexdigest()[:16]: lines
        for place, lines in places.items()
        for n in range(len(lines))
    }


def note(rule: str, where: str, at: str, say: str) -> None:
    if test := os.environ.get("PYTEST_CURRENT_TEST"):  # and not the seed
        REACHED.setdefault(test.rpartition(" ")[0], set()).add((rule, where, at))
    keep(Found(rule, where, at, say))


def asked_by() -> tuple[str, int, str, bool]:
    """The file, line and function of the application nearest to where we are now, and
    whether it looks one row up by its id there."""
    frame, by_id = sys._getframe(2), False
    while frame is not None:
        name = frame.f_code.co_filename
        if "/app/" in name and "site-packages" not in name:
            return "api" + name[name.rindex("/app/") :], frame.f_lineno, frame.f_code.co_name, by_id
        if "/tests/" in name and "/closer_look/" not in name:
            break
        by_id = frame.f_code in BY_ID
        frame = frame.f_back  # type: ignore[assignment]
    return "", 0, "", False
