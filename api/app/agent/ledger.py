"""What a run was given through a tool, and what the web tools returned (A12, A14).

Every thing a tool serves carries a short reference issued for this run (`D2` for a
document in the order `list_documents` gives it, `F7` for a fact, and so on), never a
database id. The checks resolve a finding's sides against this and nothing else, so an
agent cannot cite a page it did not read. A run is never resumed, so the ledger lives in
the work's memory for the run and is written out with the run's events when it ends.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

# A reference's letter says what it names.
PREFIX = {
    "document": "D",
    "fact": "F",  # a fact of this submission
    "earlier": "E",  # a value of an earlier submission, as the renewal comparison holds it
    "outside": "O",  # an outside finding as held (workplace safety, hazards, earlier web)
    "grade": "G",  # a hazard or crime grade as held
    "loss": "L",  # a cell of the loss grid as held
    "web": "W",  # a web finding recorded in this run
}


@dataclass
class Served:
    """One thing a tool served, under its reference. `value` is what the record held
    when it was served, read by code; `record_id` names the record behind it."""

    ref: str
    kind: str
    record_id: uuid.UUID | None
    label: str
    value: Any = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class Call:
    """One call of a workbench tool, for the steps (A3)."""

    name: str
    step: int | None
    refused: str | None  # why it was refused, if it was
    at: datetime


@dataclass
class Ledger:
    refs: dict[str, Served] = field(default_factory=dict)
    _keys: dict[tuple[str, str], str] = field(default_factory=dict)
    _counts: dict[str, int] = field(default_factory=dict)
    # (document reference, page number) -> the text served, whole.
    pages: dict[tuple[str, int], str] = field(default_factory=dict)
    # The web tools: each search with its results, each page reading with its text or
    # its failure, by the id of the event that asked for it.
    searches: list[dict[str, Any]] = field(default_factory=list)
    reads: list[dict[str, Any]] = field(default_factory=list)
    calls: list[Call] = field(default_factory=list)
    flags_spotted: int = 0
    # A playbook reading this run started: when, so another agent's run can tell.
    reading_at: datetime | None = None

    def issue(
        self,
        kind: str,
        key: str,
        label: str,
        *,
        record_id: uuid.UUID | None = None,
        value: Any = None,
        **extra: Any,
    ) -> str:
        """The reference for the thing `key` names; the same thing keeps its reference
        for the whole run, and what it holds is refreshed each time it is served."""
        ref = self._keys.get((kind, key))
        if ref is None:
            self._counts[kind] = self._counts.get(kind, 0) + 1
            ref = f"{PREFIX[kind]}{self._counts[kind]}"
            self._keys[(kind, key)] = ref
        self.refs[ref] = Served(ref, kind, record_id, label, value, dict(extra))
        return ref

    def ref_of(self, kind: str, key: str) -> str | None:
        return self._keys.get((kind, key))

    def get(self, ref: str) -> Served | None:
        return self.refs.get(ref.strip().upper())

    def called(self, name: str, step: int | None, refused: str | None = None) -> None:
        self.calls.append(Call(name, step, refused, datetime.now(UTC)))

    # -- the web, from the run's own events ----------------------------------------------

    def searched(
        self,
        event_id: str,
        query: str,
        results: list[dict[str, str]],
        at: str,
        error: str | None = None,
    ) -> None:
        self.searches.append(
            {"event_id": event_id, "query": query, "results": results, "at": at, "error": error}
        )

    def read(self, event_id: str, url: str, text: str | None, error: str | None, at: str) -> None:
        self.reads.append(
            {"event_id": event_id, "url": url, "text": text, "error": error, "at": at}
        )

    def pages_at(self, url: str) -> list[dict[str, Any]]:
        """Every page reading of `url` that returned text."""
        wanted = _same_address(url)
        return [
            r for r in self.reads if r["text"] is not None and _same_address(r["url"]) == wanted
        ]

    def failed_reads_at(self, url: str | None) -> list[dict[str, Any]]:
        wanted = _same_address(url) if url else None
        return [
            r
            for r in self.reads
            if r["text"] is None and (wanted is None or _same_address(r["url"]) == wanted)
        ]

    def titles_of(self, url: str) -> list[str]:
        """The titles the search results gave for `url`."""
        wanted = _same_address(url)
        return [
            result.get("title", "")
            for search in self.searches
            for result in search["results"]
            if _same_address(result.get("url", "")) == wanted
        ]

    def web_record(self) -> dict[str, Any]:
        """The searches made and the pages read, with their addresses and times, for the
        run's `outside_data_result`. A page's text stays in the run's stored record."""
        return {
            "searches": [
                {
                    "query": s["query"],
                    "at": s["at"],
                    "error": s.get("error"),
                    "results": [
                        {"url": r.get("url"), "title": r.get("title")} for r in s["results"]
                    ],
                }
                for s in self.searches
            ],
            "pages": [
                {"url": r["url"], "at": r["at"], "read": r["text"] is not None, "error": r["error"]}
                for r in self.reads
            ],
        }


def _same_address(url: str) -> str:
    """An address as compared: no fragment, no trailing slash, the host in lower case."""
    url = url.strip().split("#", 1)[0]
    if "://" in url:
        scheme, rest = url.split("://", 1)
        host, _, path = rest.partition("/")
        url = f"{scheme.lower()}://{host.lower()}/{path}"
    return url.rstrip("/")
