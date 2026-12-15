"""Compile a reviewed selection against a local UW Intelligence catalog.

A digest supplied independently of the package identifies the reviewed bytes.
The compiler can check consistency, never grant rights or establish who approved them.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.enums import Line

MAX_BYTES = 1024 * 1024
MAX_CATALOG_BYTES = 16 * MAX_BYTES
LINE_CODES = {
    Line.PROPERTY: "P",
    Line.GENERAL_LIABILITY: "G",
    Line.COMMERCIAL_AUTO: "A",
    Line.WORKERS_COMPENSATION: "W",
    Line.EXCESS: "X",
}
TOPIC = r"[a-z0-9][a-z0-9_-]{0,63}"
Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")]
Label = Annotated[str, Field(min_length=1, max_length=180, pattern=r"^\S[^\p{C}]*$")]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class PackageError(ValueError):
    """A safe error about release validation, without the source data."""


class Denied(PackageError):
    """The release does not permit this use."""


class Stale(PackageError):
    """The release needs a new review."""


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class Rights(_Record):
    status: Literal["simulated", "cleared", "unknown", "revoked"]
    holder: Label
    record: Identifier
    use: Literal["offline-reference"]
    limits: Label
    valid_through: date


class Edition(_Record):
    source_version: Label
    rights: Rights


class Approval(_Record):
    status: Literal["simulated", "approved", "draft", "revoked"]
    reviewer: Identifier
    record: Identifier
    approved_on: date


class _Note(_Record):
    line: Line
    topic: Annotated[str, Field(pattern=f"^{TOPIC}$")]
    note: Annotated[str, Field(min_length=1, max_length=500, pattern=r"^\S[^\p{C}]*$")]
    criterion: Identifier
    source: Identifier
    locator: Label


class Reference(_Note, Edition):
    """The approved words and the reviewed edition of the underlying source."""


class _Release(_Record):
    kind: Literal["synthetic", "reviewed"]
    organisation_id: UUID | None
    release: Identifier
    catalog_version: Label
    catalog_sha256: Digest
    approval: Approval
    review_by: date


class Selection(_Release):
    schema_version: Literal["uw-intelligence-selection-v1"]
    editions: Annotated[dict[Identifier, Edition], Field(min_length=1, max_length=500)]
    references: Annotated[list[_Note], Field(min_length=1, max_length=500)]


class Bundle(_Release):
    schema_version: Literal["uw-intelligence-reference-v2"]
    references: Annotated[tuple[Reference, ...], Field(min_length=1, max_length=500)]


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise PackageError("Duplicate JSON field")
    return obj


def _reject_constant(value: str) -> None:
    raise PackageError("Invalid JSON number")


def _object(raw: bytes, limit: int = MAX_BYTES) -> dict[str, Any]:
    if len(raw) > limit:
        raise PackageError("File exceeds its size limit")
    try:
        obj = json.loads(
            raw.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_reject_constant
        )
    except (RecursionError, ValueError):
        raise PackageError("Invalid JSON or duplicate fields") from None
    if not isinstance(obj, dict):
        raise PackageError("Expected a JSON object")
    return obj


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _check_catalog(raw: bytes, selection: Selection) -> None:
    if _digest(raw) != selection.catalog_sha256:
        raise PackageError("Catalog digest mismatch")
    catalog = _object(raw, MAX_CATALOG_BYTES)
    if (
        catalog.get("version") != selection.catalog_version
        or catalog.get("workbench_lines") != LINE_CODES
    ):
        raise PackageError("Catalog version or line mapping mismatch")
    criteria, sources = catalog.get("criteria"), catalog.get("sources")
    if not isinstance(criteria, list) or not isinstance(sources, dict):
        raise PackageError("Missing criteria or source dictionary")
    index = {}
    for item in criteria:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or item["id"] in index:
            raise PackageError("Invalid or duplicate criterion ID")
        index[item["id"]] = item
    used = {ref.source for ref in selection.references}
    if used != selection.editions.keys():
        raise PackageError("Supply one reviewed edition per selected source")
    for ref in selection.references:
        row = index.get(ref.criterion)
        if (
            row is None
            or row.get("line") != LINE_CODES[ref.line]
            or not isinstance(row.get("sources"), list)
            or ref.source not in row["sources"]
            or not isinstance(sources.get(ref.source), dict)
            or not sources[ref.source]
        ):
            raise PackageError("The selected criterion, line and source must agree")


def verify(raw: bytes, expected_sha256: str, today: date) -> Bundle:
    if _digest(raw) != expected_sha256:
        raise PackageError("Package digest mismatch")
    _object(raw)
    try:
        release = Bundle.model_validate_json(raw)
    except ValidationError:
        raise PackageError("Invalid reference package schema") from None
    simulated = release.kind == "synthetic"
    if (release.organisation_id is None) != simulated or release.approval.status != (
        "simulated" if simulated else "approved"
    ):
        raise Denied("Missing approval or incompatible release scope")
    if today < release.approval.approved_on:
        raise Denied("Approval is not in force")
    if today > release.review_by:
        raise Stale("Release review is overdue")
    seen = set()
    editions: dict[str, tuple[str, Rights]] = {}
    for ref in release.references:
        key = (ref.line, ref.topic)
        if key in seen:
            raise PackageError("A line and topic must resolve to a single note")
        seen.add(key)
        if ref.rights.status != ("simulated" if simulated else "cleared"):
            raise Denied("Source use is not cleared")
        if today > ref.rights.valid_through:
            raise Stale("A source permission has expired")
        edition = (ref.source_version, ref.rights)
        if editions.setdefault(ref.source, edition) != edition:
            raise PackageError("Conflicting editions or rights for a source")
    return release


def build(catalog: bytes, selection: bytes, today: date) -> bytes:
    _object(selection)
    try:
        chosen = Selection.model_validate_json(selection)
    except ValidationError:
        raise PackageError("Invalid selection schema") from None
    _check_catalog(catalog, chosen)
    package = chosen.model_dump(mode="json", exclude={"schema_version", "editions", "references"})
    package["schema_version"] = "uw-intelligence-reference-v2"
    package["references"] = [
        ref.model_dump(mode="json") | chosen.editions[ref.source].model_dump(mode="json")
        for ref in sorted(chosen.references, key=lambda item: (item.line, item.topic))
    ]
    raw = (json.dumps(package, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    verify(raw, _digest(raw), today)
    return raw


def read(path: Path, limit: int = MAX_BYTES) -> bytes:
    if not path.is_file():
        raise OSError("Expected a local file")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise PackageError("File exceeds its size limit")
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    compile_ = commands.add_parser("build")
    compile_.add_argument("catalog", type=Path)
    compile_.add_argument("selection", type=Path)
    compile_.add_argument("output", type=Path)
    check = commands.add_parser("verify")
    check.add_argument("package", type=Path)
    check.add_argument("expected_sha256")
    args = parser.parse_args(argv)
    today = datetime.now(UTC).date()
    try:
        if args.command == "build":
            data = build(read(args.catalog, MAX_CATALOG_BYTES), read(args.selection), today)
            with args.output.open("xb") as stream:
                stream.write(data)
            print(_digest(data))
        else:
            release = verify(read(args.package), args.expected_sha256, today)
            print(
                f"Verified {release.kind} release {release.release} "
                f"with {len(release.references)} references"
            )
    except PackageError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except OSError:
        print("Check local input files and choose an unused, writable output path", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
