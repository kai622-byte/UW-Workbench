"""Score an extraction result against the answer key, field by field.

A value counts as correct when it means the same as the labelled value once
both are read as the field's type: "$1,250,000" and 1250000 agree, as do
"03/15/2027" and 2027-03-15. Items in a list (claims, buildings) are matched
by what identifies them, the claim number for a claim, so a provider is not
marked wrong for listing claims in a different order.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.enums import DocumentType, Evidence
from app.extraction import fields
from app.extraction.interface import ExtractionResult
from app.intake import checks
from uw_synth.documents import RenderedDocument

from uw_evals.dataset import stored

_INVALID = object()


@dataclass
class FieldScore:
    labelled: int = 0
    correct: int = 0
    wrong: int = 0
    missing: int = 0
    extra: int = 0  # returned by the provider where the document has no such value

    def add(self, other: FieldScore) -> None:
        self.labelled += other.labelled
        self.correct += other.correct
        self.wrong += other.wrong
        self.missing += other.missing
        self.extra += other.extra

    @property
    def accuracy(self) -> float | None:
        return self.correct / self.labelled if self.labelled else None


@dataclass
class Mistake:
    document: str
    field: str
    expected: Any
    got: Any


@dataclass
class DocumentScore:
    filename: str
    kind: str
    layout: str
    measured: bool = True
    reason: str | None = None  # why not, when not measured
    fields: dict[str, FieldScore] = field(default_factory=dict)
    evidence: dict[str, int] = field(default_factory=dict)
    mistakes: list[Mistake] = field(default_factory=list)
    provider_version: str | None = None

    def total(self) -> FieldScore:
        total = FieldScore()
        for score in self.fields.values():
            total.add(score)
        return total


def _typed(kind: DocumentType, items: list[tuple[str, Any]]) -> dict[str, tuple[fields.Path, Any]]:
    """Path text to (path, typed value). An unreadable value is kept as invalid."""
    typed: dict[str, tuple[fields.Path, Any]] = {}
    for path_text, value in items:
        path = fields.parse_path(path_text, kind)
        if path is None or path.text in typed:
            continue
        try:
            typed[path.text] = (path, fields.coerce(path.spec, value))
        except ValueError:
            typed[path.text] = (path, _INVALID)
    return typed


def _item_keys(
    values: dict[str, tuple[fields.Path, Any]], group: fields.Group
) -> dict[int, tuple[Any, ...]]:
    """For each item of a list, the values that identify it."""
    items: dict[int, dict[str, Any]] = {}
    for path, value in values.values():
        if path.group is group and path.index is not None:
            items.setdefault(path.index, {})[path.spec.name] = value
    keys = {}
    for index, item in items.items():
        key = tuple(item.get(name, _INVALID) for name in group.key)
        keys[index] = key if _INVALID not in key else ("unidentified", index)
    return keys


def _align(
    expected: dict[str, tuple[fields.Path, Any]],
    actual: dict[str, tuple[fields.Path, Any]],
    kind: DocumentType,
) -> dict[str, tuple[fields.Path, Any]]:
    """Renumber the provider's list items to the answer key's numbering."""
    aligned: dict[str, tuple[fields.Path, Any]] = {}
    renumber: dict[tuple[str, int], int] = {}
    for group in fields.DOCUMENT_GROUPS[kind]:
        if not group.repeated:
            continue
        wanted = {key: index for index, key in _item_keys(expected, group).items()}
        spare = 10_000
        for index, key in sorted(_item_keys(actual, group).items()):
            if key in wanted:
                renumber[(group.prefix, index)] = wanted.pop(key)
            else:
                renumber[(group.prefix, index)] = spare  # an item the document does not have
                spare += 1
    for path, value in actual.values():
        position = path.index
        if position is not None:
            position = renumber[(path.group.prefix, position)]
        moved = fields.Path(path.group, position, path.spec)
        aligned[moved.text] = (moved, value)
    return aligned


def score_document(document: RenderedDocument, result: ExtractionResult) -> DocumentScore:
    kind = DocumentType(document.kind)
    score = DocumentScore(
        document.filename, document.kind, document.layout, provider_version=result.version
    )
    expected = _typed(kind, [(label.field, label.value) for label in document.labels])
    actual = _align(expected, _typed(kind, [(v.field, v.value) for v in result.values]), kind)

    def tally(path: fields.Path) -> FieldScore:
        return score.fields.setdefault(path.generic, FieldScore())

    for path_text, (path, wanted) in expected.items():
        entry = tally(path)
        entry.labelled += 1
        if path_text not in actual:
            entry.missing += 1
            score.mistakes.append(Mistake(document.filename, path_text, wanted, None))
            continue
        got = actual[path_text][1]
        if got is not _INVALID and fields.same(path.spec, got, wanted):
            entry.correct += 1
        else:
            entry.wrong += 1
            score.mistakes.append(
                Mistake(document.filename, path_text, wanted, None if got is _INVALID else got)
            )
    for path_text, (path, got) in actual.items():
        if path_text not in expected:
            tally(path).extra += 1
            score.mistakes.append(
                Mistake(document.filename, path_text, None, None if got is _INVALID else got)
            )

    # How much of what came back is backed by evidence the workbench can verify.
    values, _ = checks.check_result(stored(document), kind, result)
    score.evidence = {e.value: 0 for e in Evidence}
    for value in values:
        score.evidence[value.evidence.value] += 1
    return score


def not_measured(document: RenderedDocument, reason: str) -> DocumentScore:
    return DocumentScore(
        document.filename, document.kind, document.layout, measured=False, reason=reason
    )
