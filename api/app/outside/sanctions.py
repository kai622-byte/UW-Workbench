"""Sanctions screening (depth contract DP6 and section 21): one outside source, two
connectors.

With `LIVE_SANCTIONS_LISTS` off, the stand-in answers: the synthetic list the generator
invents (`uw_synth.depth.sanctions`), with invented names, countries and programme labels
and one planted near match in the seeded book, every result marked synthetic. With it on,
OFAC's SDN and consolidated lists answer (`app.outside.ofac`), from the copy held here;
with no copy held, a screening is stored as failed and the stand-in never fills in (OF6).
The seed screens through the stand-in whatever the setting says.

A name is close when, with case, punctuation and the legal form (LLC, Ltd., Inc. ...)
set aside, it reads at least `THRESHOLD` alike with a name on the list: an entry's own
name or, on OFAC's lists, one of its alternate names. A close name is a possible match for
a person to decide, never a finding that blocks or ends anything.

The copy of OFAC's lists (OF5) is kept through `app.storage`, one publication under its
dates (`ofac-lists/<publication>/`), each file written once and never changed. The store
writes a key once and cannot list its keys, so the publications held are numbered in the
order they arrived (`ofac-lists/held/000001.json`, ...) and the newest is the highest
number. The tick's job `keep_lists` asks OFAC once a day for the whole workbench, and
marks the day asked in `ofac-lists/checked/<day>.json`.
"""

from __future__ import annotations

import json
import re
import sys
from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from difflib import SequenceMatcher
from functools import cache, lru_cache
from math import ceil, floor
from typing import Any

import httpx
from azure.core.exceptions import ResourceNotFoundError
from sqlalchemy.orm import Session
from uw_synth.depth import sanctions as synthetic_list

from app import listeners
from app.config import get_settings
from app.enums import OutsideSource, OutsideStatus
from app.models import Organisation, OutsideDataResult, OutsideFinding, Submission, User
from app.outside import ofac
from app.storage import Store, get_store

THRESHOLD = 0.88
KIND = "sanctions_match"
# Legal forms, set aside when names are compared: they say nothing about who it is.
_FORMS = frozenset(
    {
        "llc",
        "ltd",
        "limited",
        "inc",
        "incorporated",
        "co",
        "corp",
        "corporation",
        "company",
        "plc",
        "lp",
        "llp",
        "pllc",
        "gmbh",
        "sa",
        "ag",
        "bv",
        "the",
    }
)

STAND_IN = "sanctions-stand-in"
STAND_IN_VERSION = "1"
STAND_IN_WORDS = "a stand-in list of invented names, not OFAC's"
OFAC_WORDS = "OFAC's SDN and consolidated lists"
NOT_HELD = "OFAC's lists have not been downloaded yet"


def normalise(name: str) -> str:
    words = re.sub(r"[^a-z0-9 ]+", " ", name.lower()).split()
    return " ".join(w for w in words if w not in _FORMS)


def date_words(day: date) -> str:
    """A date as the screens write it (`app.clearance.wording.date_words`)."""
    return f"{day:%b} {day.day}, {day.year}"


# -- the comparison --------------------------------------------------------------------------


@dataclass(frozen=True)
class Listed:
    """One name on a list: an entry's own, or one of its alternate names."""

    normalised: str
    name: str
    order: int  # where it stands on the list, which orders matches equally close
    entry: Mapping[str, Any]  # what a match says of the entry
    alternate: str | None = None  # the alternate's type in words ("a.k.a."), if it is one


class Names:
    """A list's names, for the comparison."""

    def __init__(self, listed: Iterable[Listed]) -> None:
        self._names = sorted((n for n in listed if n.normalised), key=lambda n: len(n.normalised))
        self._lengths = [len(n.normalised) for n in self._names]

    def __len__(self) -> int:
        return len(self._names)

    def close(self, name: str) -> list[tuple[Listed, float]]:
        """The names on the list `name` reads at least `THRESHOLD` alike with, closest
        first, with how alike.

        Exactly the names for which `SequenceMatcher(None, mine, theirs).ratio()` reaches
        the threshold. Two upper bounds of that ratio skip the rest unasked: a name whose
        length alone keeps it under, and then `real_quick_ratio` and `quick_ratio`, which
        do not depend on the order of the two names."""
        mine = normalise(name)
        if not mine:
            return []
        size = len(mine)
        low = bisect_left(self._lengths, floor(size * THRESHOLD / (2 - THRESHOLD)))
        high = bisect_right(self._lengths, ceil(size * (2 - THRESHOLD) / THRESHOLD))
        bound = SequenceMatcher(None, "", mine)
        found: list[tuple[Listed, float]] = []
        for listed in self._names[low:high]:
            bound.set_seq1(listed.normalised)
            if bound.real_quick_ratio() < THRESHOLD or bound.quick_ratio() < THRESHOLD:
                continue
            score = SequenceMatcher(None, mine, listed.normalised).ratio()
            if score >= THRESHOLD:
                found.append((listed, score))
        return sorted(found, key=lambda f: (-f[1], f[0].order))


@cache
def _stand_in_names() -> Names:
    return Names(
        Listed(
            normalised=normalise(e.name),
            name=e.name,
            order=order,
            entry={
                "name": e.name,
                "country": e.country,
                "program": e.program,
                "listed_on": e.listed_on.isoformat(),
            },
        )
        for order, e in enumerate(synthetic_list())
    )


def _ofac_names(entries: Iterable[ofac.Entry], published: Mapping[str, date]) -> Names:
    listed: list[Listed] = []
    for entry in entries:
        about = {
            "name": entry.name,
            "kind": entry.kind,
            "programmes": list(entry.programmes),
            "list": entry.list,
            "number": entry.number,
            "published": published[entry.list].isoformat(),
        }
        listed.append(Listed(normalise(entry.name), entry.name, len(listed), about))
        for kind, alternate in entry.alternates:
            listed.append(Listed(normalise(alternate), alternate, len(listed), about, kind))
    return Names(listed)


# -- who answers -----------------------------------------------------------------------------


def live() -> bool:
    """Whether OFAC's lists answer (OF2). Off by default; the test suite forces it off.
    The seed screens through the stand-in whatever it says: it is the one caller that runs
    with listeners off (`app.seed`)."""
    return get_settings().live_sanctions_lists and listeners.mode != "off"


@dataclass(frozen=True)
class Answering:
    """Who answers a screening now, and what each result it stores says of the list."""

    connector: str
    version: str
    synthetic: bool
    publication: str | None  # the publication of OFAC's lists read; None for the stand-in
    names: Names | None  # None: OFAC's lists answer but no copy is held
    about: Mapping[str, Any]


def answering() -> Answering:
    if not live():
        return Answering(
            STAND_IN,
            STAND_IN_VERSION,
            True,
            None,
            _stand_in_names(),
            {"list": "synthetic stand-in"},
        )
    held = newest()
    if held is None:
        return Answering(ofac.NAME, ofac.VERSION, False, None, None, {"list": OFAC_WORDS})
    return Answering(
        ofac.NAME,
        ofac.VERSION,
        False,
        held.publication,
        _held_names(held),
        {
            "list": OFAC_WORDS,
            "publication": held.publication,
            "published": dict(held.published),
            "entries": dict(held.entries),
        },
    )


def answered_by(result: OutsideDataResult) -> str:
    """Where a screening's answer came from, in words for a person."""
    if result.synthetic:
        return STAND_IN_WORDS
    published = (result.payload or {}).get("published") or {}
    if not published:
        return OFAC_WORDS
    days = {key: date_words(date.fromisoformat(day)) for key, day in published.items()}
    if len(set(days.values())) == 1:
        return f"{OFAC_WORDS}, published {next(iter(days.values()))}"
    return (
        f"OFAC's SDN list, published {days.get('sdn', 'unknown')}, and its consolidated list,"
        f" published {days.get('consolidated', 'unknown')}"
    )


def list_words(details: Mapping[str, Any]) -> str:
    """The list a possible match is on, in words for a person."""
    key = details.get("list")
    found = next((x for x in ofac.LISTS if x.key == key), None)
    if found is None:
        return STAND_IN_WORDS
    published = details.get("published")
    on = f"OFAC's {found.words}"
    return f"{on}, published {date_words(date.fromisoformat(published))}" if published else on


def _summary(screened: str, entry: Mapping[str, Any]) -> str:
    percent = round(float(entry["closeness"]) * 100)
    if "list" not in entry:
        return (
            f"Possible match: {screened} reads {percent}% alike with {entry['name']}"
            f" ({entry['country']}, {entry['program']})"
        )
    alias = f" ({entry['matched_as']} {entry['matched']})" if entry.get("matched_as") else ""
    programmes = entry.get("programmes") or []
    return (
        f"Possible match: {screened} reads {percent}% alike with {entry['name']}{alias}:"
        f" {entry['kind']}, {list_words(entry)}, entry {entry['number']},"
        f" programme{'s' if len(programmes) != 1 else ''} {', '.join(programmes) or 'unknown'}"
    )


def screen(
    db: Session,
    submission: Submission,
    user: User | None,
    names: list[tuple[str, Any]],
    answer: Answering | None = None,
) -> OutsideDataResult:
    """Screen `names` (each with the named insured it is, or None for the insured) and
    store the answer, with a finding for each possible match. With no copy of OFAC's lists
    held, the answer is stored as failed, with no finding."""
    answer = answer or answering()
    matches = []
    for name, named_insured_id in names:
        for listed, score in answer.names.close(name) if answer.names is not None else []:
            entry = {**listed.entry, "closeness": round(score, 3)}
            if answer.publication is not None:
                entry |= {"matched": listed.name, "matched_as": listed.alternate}
            matches.append(
                {"screened_name": name, "named_insured_id": named_insured_id, "entry": entry}
            )
    if answer.names is None:
        status = OutsideStatus.FAILED
    else:
        status = OutsideStatus.RETURNED if matches else OutsideStatus.NO_MATCH
    result = OutsideDataResult(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        insured_id=submission.insured_id,
        source=OutsideSource.SANCTIONS,
        connector=answer.connector,
        connector_version=answer.version,
        requested_by_user_id=user.id if user else None,
        requested_at=datetime.now(UTC),
        status=status,
        payload={
            "names": [name for name, _ in names],
            **answer.about,
            "threshold": THRESHOLD,
            **({"reason": NOT_HELD} if answer.names is None else {}),
            "matches": [
                {
                    **m,
                    "named_insured_id": str(m["named_insured_id"])
                    if m["named_insured_id"]
                    else None,
                }
                for m in matches
            ],
        },
        synthetic=answer.synthetic,
    )
    db.add(result)
    db.flush()
    for match in matches:
        entry = match["entry"]
        db.add(
            OutsideFinding(
                organisation_id=submission.organisation_id,
                result_id=result.id,
                kind=KIND,
                occurred_on=None,
                summary=_summary(match["screened_name"], entry),
                details={"screened_name": match["screened_name"], **entry},
                source_reference=(
                    f"{list_words(entry)}, entry {entry['number']}"
                    if "number" in entry
                    else entry["name"]
                )[:300],
                matched_name=entry["name"],
                matched_is_insured=False,
                hidden=False,
                named_insured_id=match["named_insured_id"],
            )
        )
    db.flush()
    return result


class Sanctions:
    """The source, as `app.outside.Source` describes one: its connector is whichever
    answers now."""

    key: OutsideSource = OutsideSource.SANCTIONS

    @property
    def name(self) -> str:
        return ofac.NAME if live() else STAND_IN

    @property
    def version(self) -> str:
        return ofac.VERSION if live() else STAND_IN_VERSION

    @property
    def synthetic(self) -> bool:
        return not live()

    def screen(
        self,
        db: Session,
        submission: Submission,
        user: User | None,
        names: list[tuple[str, Any]],
        answer: Answering | None = None,
    ) -> OutsideDataResult:
        return screen(db, submission, user, names, answer)

    def fetch(self, db: Session, submission: Submission, user: User | None) -> OutsideDataResult:
        """Screen the submission's names, as clearance does (`app.clearance.sanctions`)."""
        from app.clearance import sanctions

        return self.screen(db, submission, user, sanctions.names(db, submission))


SOURCE = Sanctions()


# -- the copy of OFAC's lists ----------------------------------------------------------------

PREFIX = "ofac-lists/"
_MISSING = (FileNotFoundError, ResourceNotFoundError)


class ListsFailed(Exception):
    """OFAC's lists were not downloaded; the copy held goes on answering."""


@dataclass(frozen=True)
class Held:
    """One publication of OFAC's lists held, with its number in the order they arrived."""

    number: int
    publication: str
    published: tuple[tuple[str, str], ...]  # (list, ISO date)
    entries: tuple[tuple[str, int], ...]  # (list, entries)
    alternates: tuple[tuple[str, int], ...]  # (list, alternate names)
    downloaded_at: str

    def dated(self) -> dict[str, ofac.Dated]:
        counts = dict(self.entries)
        return {
            key: ofac.Dated(date.fromisoformat(day), counts[key]) for key, day in self.published
        }


def _held_key(number: int) -> str:
    return f"{PREFIX}held/{number:06d}.json"


def _file_key(publication: str, name: str) -> str:
    return f"{PREFIX}{publication}/{name}"


def _checked_key(day: date) -> str:
    return f"{PREFIX}checked/{day.isoformat()}.json"


def _read(store: Store, key: str) -> bytes | None:
    try:
        return store.get(key)
    except _MISSING:
        return None


def _held(number: int, data: bytes) -> Held:
    record = json.loads(data)
    return Held(
        number=number,
        publication=record["publication"],
        published=tuple(sorted(record["published"].items())),
        entries=tuple(sorted(record["entries"].items())),
        alternates=tuple(sorted(record["alternates"].items())),
        downloaded_at=record["downloaded_at"],
    )


_hint = 0  # the number found newest last in this process: only where to start looking


def newest(store: Store | None = None) -> Held | None:
    """The newest publication held, or None."""
    global _hint
    store = store or get_store()
    number = _hint if _hint and _read(store, _held_key(_hint)) is not None else 0
    if number:
        while _read(store, _held_key(number + 1)) is not None:
            number += 1
    elif _read(store, _held_key(1)) is not None:
        low, high = 1, 2
        while _read(store, _held_key(high)) is not None:
            low, high = high, high * 2
        while high - low > 1:
            middle = (low + high) // 2
            found = _read(store, _held_key(middle)) is not None
            low, high = (middle, high) if found else (low, middle)
        number = low
    _hint = number
    if not number:
        return None
    data = _read(store, _held_key(number))
    return _held(number, data) if data is not None else None


@lru_cache(maxsize=2)
def _held_names(held: Held) -> Names:
    store = get_store()
    files = {name: store.get(_file_key(held.publication, name)) for name in ofac.FILES}
    dated = held.dated()
    return _ofac_names(ofac.read(files, dated), {k: d.published for k, d in dated.items()})


def keep(files: Mapping[str, bytes], dated: Mapping[str, ofac.Dated], store: Store) -> Held:
    """Keep a publication's four files and number it the newest. The files are read
    first: what is not laid out as OFAC's are is refused (`ofac.Unreadable`), not kept."""
    entries = ofac.read(files, dated)
    publication = "-".join(f"{key}-{dated[key].published.isoformat()}" for key in sorted(dated))
    for name in ofac.FILES:
        store.put(_file_key(publication, name), files[name], "text/csv")
    current = newest(store)
    if current is not None and current.publication == publication:
        return current
    record = {
        "publication": publication,
        "published": {key: d.published.isoformat() for key, d in dated.items()},
        "entries": {key: d.entries for key, d in dated.items()},
        "alternates": {
            each.key: sum(len(e.alternates) for e in entries if e.list == each.key)
            for each in ofac.LISTS
        },
        "downloaded_at": datetime.now(UTC).isoformat(),
    }
    number = current.number + 1 if current else 1
    while True:
        store.put(_held_key(number), json.dumps(record).encode(), "application/json")
        data = _read(store, _held_key(number))
        # Another keeper may have taken the number first: a key is written once.
        if data is not None and json.loads(data)["publication"] == publication:
            global _hint
            _hint = number
            return _held(number, data)
        number += 1


def newer(published: Mapping[str, ofac.Dated], held: Held | None) -> bool:
    if held is None:
        return True
    have = held.dated()
    return any(key not in have or d.published > have[key].published for key, d in published.items())


def refresh(store: Store | None = None, transport: ofac.Transport = None) -> tuple[bool, Held]:
    """Ask OFAC when its lists were published and download them only if that is newer than
    the copy held. True with what is held when it downloaded. Files that do not agree
    with the date asked (OFAC published again meanwhile) are asked once more."""
    store = store or get_store()
    current = newest(store)
    published = ofac.dates(transport)
    if current is not None and not newer(published, current):
        return False, current
    reason = ""
    for _ in range(ofac.TRIES):
        try:
            return True, keep(ofac.download(transport), published, store)
        except ofac.Unreadable as exc:
            reason = str(exc)
            published = ofac.dates(transport)
    raise ofac.Unreadable(reason)


def keep_lists(db: Session, organisation: Organisation, as_of: date) -> dict[str, Any]:
    """The tick's job (OF5): `keep_today`. It touches no database, so nothing is held
    while OFAC is awaited."""
    return keep_today()


def keep_today() -> dict[str, Any]:
    """While the setting is on, ask OFAC once a (real) day, for the whole workbench,
    whether a newer publication is out, and download only that. A day OFAC fails is
    recorded as failed (in the tick's record, and in the mark of the day) and not asked
    again that day; the copy held goes on answering."""
    if not live():
        return {"asked": 0}
    store = get_store()
    today = datetime.now(UTC).date()
    if _read(store, _checked_key(today)) is not None:
        current = newest(store)
        return {"asked": 0, "held": current.publication if current else None}
    try:
        downloaded, held = refresh(store)
    except (ofac.ServiceFailed, ofac.Unreadable, httpx.HTTPError) as exc:
        mark = {"asked_at": datetime.now(UTC).isoformat(), "failed": str(exc)[:500]}
        store.put(_checked_key(today), json.dumps(mark).encode(), "application/json")
        raise ListsFailed(f"OFAC's lists were not downloaded: {exc}") from exc
    mark = {"asked_at": datetime.now(UTC).isoformat(), "held": held.publication}
    store.put(_checked_key(today), json.dumps(mark).encode(), "application/json")
    return {"asked": 1, "downloaded": int(downloaded), "held": held.publication}


# -- make ofac-lists -------------------------------------------------------------------------


def main() -> int:
    """Download OFAC's lists now if a newer publication is out, and print what is held."""
    from app import storage

    storage.ensure_container()
    try:
        downloaded, held = refresh()
    except (ofac.ServiceFailed, ofac.Unreadable, httpx.HTTPError) as exc:
        print(f"OFAC's lists were not downloaded: {exc}")
        return 1
    alternates = dict(held.alternates)
    print("Downloaded" if downloaded else "Already held; OFAC has published nothing newer")
    for each in ofac.LISTS:
        dated = held.dated()[each.key]
        print(
            f"  OFAC's {each.words}: published {date_words(dated.published)},"
            f" {dated.entries:,} entries, {alternates[each.key]:,} alternate names"
        )
    total = sum(n for _, n in held.entries) + sum(alternates.values())
    print(f"  {total:,} names in all, kept as {PREFIX}{held.publication}/")
    if not get_settings().live_sanctions_lists:
        print("LIVE_SANCTIONS_LISTS is off: the stand-in answers screening until it is on")
    return 0


if __name__ == "__main__":
    sys.exit(main())
