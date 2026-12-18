"""Sanctions screening (depth contract DP6 and section 21): one outside source, two
connectors.

With `LIVE_SANCTIONS_LISTS` off, the stand-in answers: the synthetic list the generator
invents (`uw_synth.depth.sanctions`), with invented names, countries and programme labels
and one planted near match in the seeded book, every result marked synthetic. With it on,
OFAC's SDN and consolidated lists answer (`app.outside.ofac`), from the copy held here;
with no copy that can be read, a screening is stored as failed, saying why, and the
stand-in never fills in (OF6). The seed screens through the stand-in whatever the setting
says.

A name is close when, with accents folded, case, punctuation and the legal form (LLC,
Ltd., Inc. ...) set aside, it reads at least `THRESHOLD` alike with a name on the list: an
entry's own name or, on OFAC's lists, one of its alternate names. A close name is a
possible match for a person to decide, never a finding that blocks or ends anything.

The copy of OFAC's lists (OF5) is kept through `app.storage`. Once a day the tick's job
`keep_lists` (or `make ofac-lists`, now) downloads the four files and names the
publication by each list's date and count and the start of the files' SHA-256, so a
change of one day that alters no count is a publication of its own. One not held before
and not older than the newest is kept under its name (`ofac-lists/<publication>/`), each
file written once and read back against the hash, and marked seen. The store writes a key
once and cannot list its keys, so the publications held are numbered in the order they
arrived (`ofac-lists/held/000001.json`, ...) and the newest is the highest number; one
seen before that comes back (a stale answer of OFAC's file store) is not numbered again.
The day asked is marked in `ofac-lists/checked/<day>.json`.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import re
import sys
import threading
import unicodedata
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from difflib import SequenceMatcher
from functools import cache
from math import ceil, floor
from time import monotonic
from typing import Any

from azure.core.exceptions import ResourceNotFoundError
from sqlalchemy.orm import Session
from uw_synth.sanctions import SANCTIONS

from app import listeners
from app.clearance.wording import date_words
from app.config import get_settings
from app.enums import OutsideSource, OutsideStatus
from app.models import Organisation, OutsideDataResult, OutsideFinding, Submission, User
from app.outside import ofac
from app.storage import IntegrityError, Store, get_store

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
NOT_COMPARED = "could not be compared: it has no Latin letters or digits"


def normalise(name: str) -> str:
    """A name as it is compared: accents folded, case and punctuation set aside, and the
    legal form left out, unless the name is nothing but legal forms."""
    folded = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    words = re.sub(r"[^a-z0-9 ]+", " ", folded.lower()).split()
    return " ".join([w for w in words if w not in _FORMS] or words)


def screened_key(name: str) -> str:
    """A name screened as it is compared, so a correction that changes nothing compared
    ("Acme Ltd" to "Acme Ltd.") is the same name; one with nothing to compare, as typed."""
    return normalise(name or "") or " ".join((name or "").lower().split())


def entry_key(entry: Mapping[str, Any]) -> tuple[Any, ...]:
    """Which entry a match is on: on OFAC's lists the list and the entry's number, on the
    stand-in its name. The two never meet, so a decision on one never carries to the other."""
    if "list" in entry:
        return (ofac.NAME, entry["list"], entry["number"])
    return (STAND_IN, entry["name"])


def match_key(screened_name: str, entry: Mapping[str, Any]) -> tuple[Any, ...]:
    """One possible match: a name screened and an entry (a finding's `details` hold both)."""
    return (screened_key(screened_name), *entry_key(entry))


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
            normalised=normalise(name),
            name=name,
            order=order,
            entry={
                "name": name,
                "country": country,
                "program": program,
                "listed_on": listed_on,
            },
        )
        for order, (name, country, program, listed_on) in enumerate(SANCTIONS)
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
    names: Names | None  # None: OFAC's lists answer but no copy that can be read is held
    about: Mapping[str, Any]
    number: int | None = None  # the publication's number in the order they arrived
    reason: str | None = None  # why no copy can be read, when none can


UNREADABLE = "OFAC's copy of the lists could not be read"


def _unreadable(exc: Exception) -> str:
    """Why the copy cannot be read, in words for a person, from what failed."""
    said = str(exc)
    return said if said.startswith(UNREADABLE) else f"{UNREADABLE} ({said})"[:300]


def answering() -> Answering:
    """Who answers a screening now, with the list's names, reading the newest publication
    afresh. With OFAC's lists answering and no copy that can be read (none held, the store
    failing, a file missing or not what was downloaded), there are no names and the reason
    says why. A failure is remembered for a minute, so an outage is not asked again on
    every screening."""
    if not live():
        return Answering(
            STAND_IN,
            STAND_IN_VERSION,
            True,
            None,
            _stand_in_names(),
            {"list": "synthetic stand-in"},
        )
    try:
        held = newest()
        if held is None:
            return _no_copy(NOT_HELD)
        names = _held_names(held)
    except Exception as exc:
        return _no_copy(_unreadable(exc))
    return Answering(
        ofac.NAME,
        ofac.VERSION,
        False,
        held.publication,
        names,
        {
            "list": OFAC_WORDS,
            "publication": held.publication,
            "held": held.number,
            "published": dict(held.published),
            "entries": dict(held.entries),
        },
        number=held.number,
    )


def _no_copy(reason: str) -> Answering:
    return Answering(ofac.NAME, ofac.VERSION, False, None, None, {"list": OFAC_WORDS}, None, reason)


@dataclass(frozen=True)
class Answerer:
    """Who answers now, without the list's names: what the hand-off's hold compares a
    file's last screening with."""

    connector: str
    publication: str | None
    number: int | None
    unreadable: str | None = None  # why the copy cannot be read just now


def answerer(*, fresh: bool = False) -> Answerer:
    """Who answers now. Not `fresh`, from what this process found in the last minute; the
    hand-off itself reads it afresh."""
    if not live():
        return Answerer(STAND_IN, None, None)
    try:
        held = newest(fresh=fresh)
    except Exception as exc:
        return Answerer(ofac.NAME, None, None, _unreadable(exc))
    if held is None:
        return Answerer(ofac.NAME, None, None)
    failed = _names_failed.get(held.publication)
    if failed is not None and monotonic() - failed[0] < NEWEST_LIFE_SECONDS:
        return Answerer(ofac.NAME, held.publication, held.number, failed[1])
    return Answerer(ofac.NAME, held.publication, held.number)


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


@dataclass
class Compared:
    """What a screening found: one possible match per name screened and entry, and the
    names that could not be compared."""

    matches: list[dict[str, Any]] = field(default_factory=list)
    not_compared: list[str] = field(default_factory=list)


def compare(names: list[tuple[str, Any]], answer: Answering) -> Compared:
    """Each name (with the named insured it is, or None for the insured) against the list
    that answers. An entry close through more than one of its names is one possible match,
    through the closest, its own name before an alternate one."""
    found = Compared()
    if answer.names is None:
        return found
    for name, named_insured_id in names:
        if not normalise(name):
            found.not_compared.append(name)
            continue
        seen: set[tuple[Any, ...]] = set()
        for listed, score in answer.names.close(name):
            if (which := entry_key(listed.entry)) in seen:
                continue
            seen.add(which)
            entry = {**listed.entry, "closeness": round(score, 3)}
            if answer.publication is not None:
                entry |= {"matched": listed.name, "matched_as": listed.alternate}
            found.matches.append(
                {"screened_name": name, "named_insured_id": named_insured_id, "entry": entry}
            )
    return found


def described(match: Mapping[str, Any]) -> dict[str, Any]:
    """What a finding says of a possible match."""
    entry = match["entry"]
    return {
        "summary": _summary(match["screened_name"], entry),
        "details": {"screened_name": match["screened_name"], **entry},
        "source_reference": (
            f"{list_words(entry)}, entry {entry['number']}" if "number" in entry else entry["name"]
        )[:300],
        "matched_name": entry["name"],
    }


def store(
    db: Session,
    submission: Submission,
    user: User | None,
    names: list[tuple[str, Any]],
    answer: Answering,
    compared: Compared,
    new: Callable[[Mapping[str, Any]], bool] = lambda match: True,
) -> OutsideDataResult:
    """Store a screening's answer, with a finding for each possible match `new` admits.
    With no copy of OFAC's lists that can be read, the answer is stored as failed, with no
    finding and the reason."""
    if answer.names is None:
        status = OutsideStatus.FAILED
    else:
        status = OutsideStatus.RETURNED if compared.matches else OutsideStatus.NO_MATCH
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
            **({"reason": answer.reason or NOT_HELD} if answer.names is None else {}),
            **({"not_compared": compared.not_compared} if compared.not_compared else {}),
            "matches": [
                {
                    **m,
                    "named_insured_id": str(m["named_insured_id"])
                    if m["named_insured_id"]
                    else None,
                }
                for m in compared.matches
            ],
        },
        synthetic=answer.synthetic,
    )
    db.add(result)
    db.flush()
    for match in compared.matches:
        if not new(match):
            continue
        db.add(
            OutsideFinding(
                organisation_id=submission.organisation_id,
                result_id=result.id,
                kind=KIND,
                occurred_on=None,
                matched_is_insured=False,
                hidden=False,
                named_insured_id=match["named_insured_id"],
                **described(match),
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

    def fetch(self, db: Session, submission: Submission, user: User | None) -> OutsideDataResult:
        """Screen the submission's names through clearance's one screening path, and give
        the file's last screening."""
        from app.clearance import sanctions

        sanctions.screen(db, submission, user)
        found = sanctions.last(db, submission)
        assert found is not None, "a screening is stored whenever none was"
        return found


SOURCE = Sanctions()


# -- the copy of OFAC's lists ----------------------------------------------------------------

PREFIX = "ofac-lists/"
_MISSING = (FileNotFoundError, ResourceNotFoundError)
NEWEST_LIFE_SECONDS = 60.0  # how long a process trusts what it found of the copy


class ListsFailed(Exception):
    """OFAC's lists were not downloaded; the copy held goes on answering."""


class Moved(ListsFailed):
    """Another keeper registered a publication while this one downloaded."""


MOVED = "the register of OFAC's lists moved while they were downloaded"


@dataclass(frozen=True)
class Held:
    """One publication of OFAC's lists held, with its number in the order they arrived.
    Its identity is the SHA-256 of its four files; `publication` names it for a person."""

    number: int
    publication: str
    sha256: str
    published: tuple[tuple[str, str], ...]  # (list, ISO date)
    entries: tuple[tuple[str, int], ...]  # (list, entries)
    alternates: tuple[tuple[str, int], ...]  # (list, alternate names)

    def dated(self) -> dict[str, ofac.Dated]:
        counts = dict(self.entries)
        return {
            key: ofac.Dated(date.fromisoformat(day), counts[key]) for key, day in self.published
        }


def _held_key(number: int) -> str:
    return f"{PREFIX}held/{number:06d}.json"


def _file_key(sha256: str, name: str) -> str:
    return f"{PREFIX}files/{sha256}/{name}"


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
        sha256=record["sha256"],
        published=tuple(sorted(record["published"].items())),
        entries=tuple(sorted(record["entries"].items())),
        alternates=tuple(sorted(record["alternates"].items())),
    )


def digest(files: Mapping[str, bytes]) -> str:
    """The SHA-256 of the four files, each under its name, in a fixed order."""
    found = hashlib.sha256()
    for name in ofac.FILES:
        data = files[name]
        found.update(name.encode() + b"\0" + len(data).to_bytes(8, "big") + data)
    return found.hexdigest()


def publication_of(dated: Mapping[str, ofac.Dated], sha256: str) -> str:
    """A publication's name for a person: each list's date and number of entries, and the
    start of the files' hash, which is its identity."""
    lists = "-".join(
        f"{key}-{dated[key].published.isoformat()}-{dated[key].entries}" for key in sorted(dated)
    )
    return f"{lists}-{sha256[:12]}"


def _earlier(dated: Mapping[str, ofac.Dated], held: Held) -> bool:
    """Whether a list of `dated` was published before the same list of `held`."""
    have = held.dated()
    return any(key in have and d.published < have[key].published for key, d in dated.items())


_hint = 0  # the number found newest last in this process: only where to start looking
_newest_found: tuple[float, Held | None] | None = None  # when, and what
_newest_failed: tuple[float, str] | None = None  # when the default store last failed, and why


def newest(store: Store | None = None, *, fresh: bool = True) -> Held | None:
    """The newest publication held, or None: the highest number, looked for from the one
    found last, or by doubling and halving in a process that has not looked yet. For the
    default store, a failure is remembered for a minute and said again (as an exception
    whose words start with `UNREADABLE`); not `fresh`, so is the last minute's answer."""
    global _hint, _newest_found, _newest_failed
    default = store is None
    if default:
        if _newest_failed is not None and monotonic() - _newest_failed[0] < NEWEST_LIFE_SECONDS:
            raise ListsFailed(_newest_failed[1])
        if not fresh and _newest_found is not None:
            when, held = _newest_found
            if monotonic() - when < NEWEST_LIFE_SECONDS:
                return held
    try:
        held = _look(store or get_store())
    except Exception as exc:
        if default:
            _newest_failed = (monotonic(), _unreadable(exc))
            raise ListsFailed(_newest_failed[1]) from exc
        raise
    if default:
        _newest_found, _newest_failed = (monotonic(), held), None
    return held


def _look(store: Store) -> Held | None:
    global _hint

    def at(number: int) -> bytes | None:
        return _read(store, _held_key(number)) if number > 0 else None

    number, data = _hint, at(_hint)
    if data is None:
        number, data = 1, at(1)
        if data is None:
            _hint = 0
            return None
        high, above = 2, at(2)
        while above is not None:
            number, data, high = high, above, high * 2
            above = at(high)
        while high - number > 1:
            middle = (number + high) // 2
            if (found := at(middle)) is not None:
                number, data = middle, found
            else:
                high = middle
    while (following := at(number + 1)) is not None:
        number, data = number + 1, following
    _hint = number
    return _held(number, data)


def _registered(store: Store) -> list[Held]:
    """Every publication held, 1 to the newest: the keeper's reading, once a day."""
    found: list[Held] = []
    while (data := _read(store, _held_key(len(found) + 1))) is not None:
        found.append(_held(len(found) + 1, data))
    return found


_names_lock = threading.Lock()
_names_loaded: dict[str, Names] = {}  # by publication: the newest two read in this process
_names_failed: dict[str, tuple[float, str]] = {}  # by publication: when building failed, why


def _stored(store: Store, sha256: str) -> dict[str, bytes]:
    """A publication's files as stored, refused unless they are what was downloaded."""
    files = {n: store.get(_file_key(sha256, n)) for n in ofac.FILES}
    if digest(files) != sha256:
        raise ofac.Unreadable(f"the stored copy of {sha256[:12]} is not what was downloaded")
    return files


def _held_names(held: Held) -> Names:
    """A publication's names, read from the store once in a process however many threads
    screen at the same moment; a reader waits only while the names are first built. A
    copy that could not be read is not read again for a minute."""
    found = _names_loaded.get(held.publication)
    if found is not None:
        return found
    failed = _names_failed.get(held.publication)
    if failed is not None and monotonic() - failed[0] < NEWEST_LIFE_SECONDS:
        raise ListsFailed(failed[1])
    with _names_lock:
        found = _names_loaded.get(held.publication)
        if found is None:
            try:
                dated = held.dated()
                files = _stored(get_store(), held.sha256)
                published = {k: d.published for k, d in dated.items()}
                found = _ofac_names(ofac.read(files, dated), published)
            except Exception as exc:
                _names_failed[held.publication] = (monotonic(), _unreadable(exc))
                raise ListsFailed(_names_failed[held.publication][1]) from exc
            _names_failed.pop(held.publication, None)
            loaded = dict(_names_loaded)
            while len(loaded) >= 2:
                del loaded[next(iter(loaded))]
            loaded[held.publication] = found
            _names_loaded.clear()
            _names_loaded.update(loaded)
        return found


def forget() -> None:
    """Forget what this process read of the copy (the tests' stores come and go)."""
    global _hint, _newest_found, _newest_failed
    with _names_lock:
        _names_loaded.clear()
        _names_failed.clear()
    _hint, _newest_found, _newest_failed = 0, None, None


def register(
    files: Mapping[str, bytes],
    dated: Mapping[str, ofac.Dated],
    store: Store,
    seen: int | None = None,
) -> tuple[str, Held | None]:
    """Register a download in the numbered records, the one registry of what is held.

    "held": it is the newest held. "older": its content is held under an earlier number
    (an older publication come back), or it is dated before the newest held; neither is
    numbered. "downloaded": numbered the newest. The files are read first (what is not
    laid out as OFAC's are is refused, `ofac.Unreadable`), then stored under their hash and
    read back, and only then the record is written: a failure before it registers nothing.
    A download may be numbered only directly after `seen`, the newest number before it
    began (by default, the newest at the scan): the number after it is claimed by writing
    it once and reading it back. If another keeper registered anything meanwhile, the
    download may be older than what it registered, so it is never numbered above it:
    `Moved` is raised, and the keeper fetches again."""
    global _hint, _newest_found
    entries = ofac.read(files, dated)
    sha256 = digest(files)
    held = _registered(store)
    for found in held:
        if found.sha256 == sha256:
            return ("held" if found is held[-1] else "older"), held[-1]
    seen = len(held) if seen is None else seen
    if len(held) != seen:
        raise Moved(MOVED)
    if held and _earlier(dated, held[-1]):
        return "older", held[-1]
    for name in ofac.FILES:
        try:
            store.put(_file_key(sha256, name), files[name], "text/csv")
        except IntegrityError:
            raise ofac.Unreadable(
                f"the stored copy of {sha256[:12]} is not what was downloaded"
            ) from None
    _stored(store, sha256)
    record = json.dumps(
        {
            "publication": publication_of(dated, sha256),
            "sha256": sha256,
            "published": {key: d.published.isoformat() for key, d in dated.items()},
            "entries": {key: d.entries for key, d in dated.items()},
            "alternates": {
                each.key: sum(len(e.alternates) for e in entries if e.list == each.key)
                for each in ofac.LISTS
            },
            "downloaded_at": datetime.now(UTC).isoformat(),
        }
    ).encode()
    number = seen + 1
    # A concurrent keeper can register the same publication at a different time.
    # The winning record's digest below determines whether we need to fetch again.
    with contextlib.suppress(IntegrityError):
        store.put(_held_key(number), record, "application/json")
    data = _read(store, _held_key(number))
    if data is None:
        raise ListsFailed(f"the record of publication {number} could not be read back")
    there = _held(number, data)
    if there.sha256 != sha256:
        raise Moved(MOVED)
    _hint, _newest_found = number, None
    return "downloaded", there


def refresh(
    store: Store | None = None, transport: ofac.Transport = None
) -> tuple[str, Held | None]:
    """Download OFAC's lists and register them (`register`) directly after the newest
    publication held before the download began, and build the names of a publication
    newly held, so the first screening does not. Files that do not agree with the dates
    and counts read at the head of the exports (OFAC published again meanwhile), and a
    download during which another keeper registered a publication, are fetched again, at
    most `ofac.TRIES` times in all."""
    store = store or get_store()
    failure: Exception = ofac.Unreadable("no answer")
    for _ in range(ofac.TRIES):
        before = newest(store)
        dated = ofac.dates(transport)
        files = ofac.download(transport)
        try:
            ofac.read(files, dated)
            outcome, held = register(files, dated, store, before.number if before else 0)
        except (ofac.Unreadable, Moved) as exc:
            failure = exc
            continue
        if outcome == "downloaded" and held is not None:
            _held_names(held)
        return outcome, held
    raise failure


def keep_lists(db: Session, organisation: Organisation, as_of: date) -> dict[str, Any]:
    """The tick's job (OF5): `keep_today`. It touches no database, so nothing is held
    while OFAC is awaited."""
    return keep_today()


def keep_today() -> dict[str, Any]:
    """While the setting is on, download OFAC's lists once a (real) day, for the whole
    workbench, and keep them if they are a publication not held before. A day that fails
    is recorded as failed (in the tick's record, and in the mark of the day) and not asked
    again that day; the copy held goes on answering."""
    if not live():
        return {"asked": 0}
    store = get_store()
    today = datetime.now(UTC).date()
    if _read(store, _checked_key(today)) is not None:
        current = newest(store)
        return {"asked": 0, "held": current.publication if current else None}
    try:
        outcome, held = refresh(store)
    except Exception as exc:
        mark = {"asked_at": datetime.now(UTC).isoformat(), "failed": str(exc)[:500]}
        store.put(_checked_key(today), json.dumps(mark).encode(), "application/json")
        raise ListsFailed(f"OFAC's lists were not downloaded: {exc}") from exc
    publication = held.publication if held else None
    done = {"asked_at": datetime.now(UTC).isoformat(), "outcome": outcome, "held": publication}
    store.put(_checked_key(today), json.dumps(done).encode(), "application/json")
    return {"asked": 1, "outcome": outcome, "held": publication}


# -- make ofac-lists -------------------------------------------------------------------------

OUTCOMES = {
    "downloaded": "Downloaded a publication not held before; it answers from now on",
    "held": "Downloaded; it is the publication already held",
    "older": "Downloaded an older publication than the newest held; it was not numbered",
}


def main() -> int:
    """Download OFAC's lists now, keep them if they are a publication not held before, and
    print what is held."""
    from app import storage

    storage.ensure_container()
    try:
        outcome, held = refresh()
    except Exception as exc:
        print(f"OFAC's lists were not downloaded: {exc}")
        return 1
    print(OUTCOMES[outcome])
    if held is None:
        return 1
    alternates = dict(held.alternates)
    for each in ofac.LISTS:
        dated = held.dated()[each.key]
        print(
            f"  OFAC's {each.words}: published {date_words(dated.published)},"
            f" {dated.entries:,} entries, {alternates[each.key]:,} alternate names"
        )
    total = sum(n for _, n in held.entries) + sum(alternates.values())
    print(f"  {total:,} names in all, publication {held.publication}")
    print(f"  kept as {PREFIX}files/{held.sha256}/")
    if not get_settings().live_sanctions_lists:
        print("LIVE_SANCTIONS_LISTS is off: the stand-in answers screening until it is on")
    return 0


if __name__ == "__main__":
    sys.exit(main())
