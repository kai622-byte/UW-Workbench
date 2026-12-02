"""OFAC's published lists: the connector `ofac-lists` (depth contract section 21).

The only code that calls OFAC's Sanctions List Service. It asks the date each list was
published (`dates`), downloads the four files (`download`) and reads them into entries
with their alternate names (`read`). It touches no database, so no session is held while
the service is awaited; `app.outside.sanctions` keeps the copy and compares the names.

The date comes from the head of each list's XML export (`publshInformation`, OFAC's own
spelling), which says when the list was published and how many entries it holds; only
the first bytes are read. Whether the files are a new publication is decided from their
content (`app.outside.sanctions.refresh`), since a day's change may alter no date or
count. The address
the service redirects a download to carries a folder date that is not the publication's
(seen 30 November 2026: a folder dated the 20th held the list published on the 23rd), so
it is not read.

What leaves the workbench (OF11): requests for these files, under a fixed client name with
no contact detail. The service hands each file to its own file store by a redirect, so
that host is the only other one asked. No insured's name, reference or person is sent.

Layout of the files (no header row; a blank is "-0-"; the file ends with a Ctrl-Z line):
`SDN.CSV` and `CONS_PRIM.CSV` hold an entry a row in 12 columns (number, name, kind,
programmes, title, call sign, vessel type, tonnage, gross tonnage, flag, owner, remarks),
a blank kind being an entity and several programmes written "A] [B". `ALT.CSV` and
`CONS_ALT.CSV` hold an alternate name a row in 5 columns (entry number, alternate number,
type, name, remarks), the type being "aka", "fka" or "nka".
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

import httpx

NAME = "ofac-lists"
VERSION = "1"
USER_AGENT = "uw-workbench-ofac-lists/1"
EXPORTS = "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/"
# Where the service redirects every download (seen 30 November 2026).
FILE_STORE = "wc2h-sls-prod-public-published.s3.us-gov-west-1.amazonaws.com"
HOSTS = frozenset({httpx.URL(EXPORTS).host, FILE_STORE})
TIMEOUT_SECONDS = 60.0
TRIES = 2  # a request that fails is asked once more (OF5)
HEAD_BYTES = 2048  # enough of an XML export to hold its publication date and count


@dataclass(frozen=True)
class OfacList:
    key: str
    words: str  # as the screen names it
    entries: str
    alternates: str
    export: str  # the XML export whose head says when the list was published


LISTS = (
    OfacList("sdn", "SDN list", "SDN.CSV", "ALT.CSV", "SDN.XML"),
    OfacList(
        "consolidated", "consolidated list", "CONS_PRIM.CSV", "CONS_ALT.CSV", "CONSOLIDATED.XML"
    ),
)
FILES = tuple(name for found in LISTS for name in (found.entries, found.alternates))
BLANK = "-0-"
KINDS = {"": "entity", "individual": "individual", "vessel": "vessel", "aircraft": "aircraft"}
ALTERNATE_TYPES = {"aka": "a.k.a.", "fka": "f.k.a.", "nka": "n.k.a."}
ENTRY_COLUMNS = 12
ALTERNATE_COLUMNS = 5
END_OF_FILE = "\x1a"


class ServiceFailed(Exception):
    """The service did not give what was asked, after the one more try."""


class Unreadable(ValueError):
    """A file not laid out as OFAC's are, naming the file and the line."""


@dataclass(frozen=True)
class Dated:
    """When a list was published, and how many entries OFAC says it holds."""

    published: date
    entries: int


@dataclass(frozen=True)
class Entry:
    list: str  # the key of its list in LISTS
    number: int
    name: str
    kind: str
    programmes: tuple[str, ...]
    alternates: tuple[tuple[str, str], ...]  # (type in words, name)


# -- asking the service ----------------------------------------------------------------------

Transport = httpx.BaseTransport | None
# A test installs a transport of its own; None is the network.
TRANSPORT: Transport = None


class Refused(httpx.RequestError):
    """A request to a host other than the service and its file store, or not over https."""


def _only_the_service(request: httpx.Request) -> None:
    if request.url.scheme != "https" or request.url.host not in HOSTS:
        raise Refused(f"not OFAC's list service: {request.url.host}", request=request)


def _client(transport: Transport) -> httpx.Client:
    return httpx.Client(
        timeout=TIMEOUT_SECONDS,
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
        event_hooks={"request": [_only_the_service]},
        transport=transport if transport is not None else TRANSPORT,
    )


def _asked(client: httpx.Client, name: str, *, head: bool) -> bytes:
    """A file's bytes, or only its first `HEAD_BYTES` when `head`. Asked once more when
    the service does not answer, answers with an error, or answers empty."""
    reason = "no answer"
    for _ in range(TRIES):
        headers = {"Range": f"bytes=0-{HEAD_BYTES - 1}"} if head else {}
        try:
            with client.stream("GET", EXPORTS + name, headers=headers) as response:
                if response.status_code not in (200, 206):
                    reason = f"answered with status {response.status_code}"
                    continue
                if head:
                    body = b""
                    for chunk in response.iter_bytes():
                        body += chunk
                        if len(body) >= HEAD_BYTES:
                            break
                else:
                    body = response.read()
        except httpx.HTTPError as exc:
            reason = f"did not answer ({type(exc).__name__})"
            continue
        if not body.strip():
            reason = "answered empty"
            continue
        return body
    raise ServiceFailed(f"{name}: {reason}")


_PUBLISHED = re.compile(rb"<Publish_Date>\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*</Publish_Date>")
_COUNT = re.compile(rb"<Record_Count>\s*(\d+)\s*</Record_Count>")


def dated(head: bytes, name: str) -> Dated:
    """The publication date and entry count at the head of an XML export."""
    published, count = _PUBLISHED.search(head), _COUNT.search(head)
    if published is None or count is None:
        raise Unreadable(f"{name}: no publication date and count at its head")
    month, day, year = (int(x) for x in published.groups())
    try:
        return Dated(date(year, month, day), int(count.group(1)))
    except ValueError as exc:
        raise Unreadable(f"{name}: the publication date at its head is not a date ({exc})") from exc


def dates(transport: Transport = None) -> dict[str, Dated]:
    """When each list was last published, by its key, without downloading the lists."""
    with _client(transport) as client:
        found: dict[str, Dated] = {}
        for each in LISTS:
            found[each.key] = dated(_asked(client, each.export, head=True), each.export)
        return found


def download(transport: Transport = None) -> dict[str, bytes]:
    """The four files, by name."""
    with _client(transport) as client:
        return {name: _asked(client, name, head=False) for name in FILES}


# -- reading the files -----------------------------------------------------------------------


def _text(data: bytes) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def _rows(data: bytes, name: str, columns: int) -> list[tuple[int, list[str]]]:
    """The rows of a file with their line numbers, each with exactly `columns` cells."""
    found = []
    for line, row in enumerate(csv.reader(io.StringIO(_text(data), newline="")), start=1):
        if not row or row == [END_OF_FILE] or (len(row) == 1 and not row[0].strip()):
            continue
        if len(row) != columns:
            raise Unreadable(f"{name}, line {line}: {len(row)} columns, not {columns}")
        found.append((line, [cell.strip() for cell in row]))
    return found


def _cell(value: str) -> str:
    return "" if value == BLANK else value


def _number(value: str, name: str, line: int) -> int:
    if not value.isdigit():
        raise Unreadable(f"{name}, line {line}: the entry number {value!r} is not a number")
    return int(value)


def _programmes(value: str) -> tuple[str, ...]:
    return tuple(p.strip(" []") for p in _cell(value).split("] [") if p.strip(" []"))


def read(files: Mapping[str, bytes], published: Mapping[str, Dated]) -> list[Entry]:
    """Every entry of both lists with its alternate names. A row not laid out as OFAC's
    are is refused, naming the file and the line, and so is a list whose number of entries
    is not the one its export gave with the date: the files are then of another
    publication than the date asked."""
    entries: list[Entry] = []
    for each in LISTS:
        own = _entries(files[each.entries], each)
        expected = published[each.key]
        if len(own) != expected.entries:
            raise Unreadable(
                f"{each.entries} holds {len(own)} entries where OFAC's list published"
                f" {expected.published.isoformat()} holds {expected.entries}"
            )
        alternates = _alternates(files[each.alternates], each.alternates, own)
        entries.extend(
            Entry(
                list=each.key,
                number=number,
                name=name,
                kind=kind,
                programmes=programmes,
                alternates=tuple(alternates.get(number, ())),
            )
            for number, (name, kind, programmes) in own.items()
        )
    return entries


def _entries(data: bytes, each: OfacList) -> dict[int, tuple[str, str, tuple[str, ...]]]:
    """Each entry's name, kind and programmes, by its number."""
    found: dict[int, tuple[str, str, tuple[str, ...]]] = {}
    for line, row in _rows(data, each.entries, ENTRY_COLUMNS):
        where = f"{each.entries}, line {line}"
        number = _number(row[0], each.entries, line)
        name, kind = _cell(row[1]), _cell(row[2]).lower()
        if not name:
            raise Unreadable(f"{where}: an entry with no name")
        if kind not in KINDS:
            raise Unreadable(f"{where}: the kind {row[2]!r} is not one of OFAC's")
        if number in found:
            raise Unreadable(f"{where}: entry {number} is listed twice")
        found[number] = (name, KINDS[kind], _programmes(row[3]))
    return found


def _alternates(
    data: bytes, name: str, own: Mapping[int, object]
) -> dict[int, list[tuple[str, str]]]:
    """Each entry's alternate names, with their type in words, by the entry's number."""
    found: dict[int, list[tuple[str, str]]] = {}
    for line, row in _rows(data, name, ALTERNATE_COLUMNS):
        where = f"{name}, line {line}"
        number = _number(row[0], name, line)
        kind, alternate = _cell(row[2]).lower(), _cell(row[3])
        if number not in own:
            raise Unreadable(f"{where}: entry {number} is not on the list")
        if kind not in ALTERNATE_TYPES:
            raise Unreadable(f"{where}: the type {row[2]!r} is not one of OFAC's")
        if not alternate:
            raise Unreadable(f"{where}: an alternate with no name")
        found.setdefault(number, []).append((ALTERNATE_TYPES[kind], alternate))
    return found
