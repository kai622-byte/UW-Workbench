"""The answer key written beside rendered emails has one serialization,
`RenderedEmail.answer_key_entry`. The sample inbox writes its entries as they are; the
demonstration cases add what was planted and the sources (`test_real_business_cases.py`,
which holds their side: this file reads nothing of the cases that name real businesses)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from uw_synth import cli, generate
from uw_synth.documents import RenderedEmail

EMAIL_KEYS = ["email", "expected", "submissions", "documents"]
DOCUMENT_KEYS = ["filename", "kind", "layout", "submission", "labels"]
LABEL_KEYS = ["field", "value", "page", "cell", "text"]

# What `make inbox` renders: the eight submissions after the seeded fifty.
INBOX = cli.sample_inbox(generate(count=58), 50)
COMBINED = next(e for e in INBOX if len(e.submission_references) == 2)


def _by_hand(email: RenderedEmail) -> dict[str, Any]:
    """The entry spelled out field by field, as each writer built it before they shared one
    serialization: what the shared one is held to."""
    return {
        "email": email.filename,
        "expected": email.expected,
        "submissions": email.submission_references,
        "documents": [
            {
                "filename": d.filename,
                "kind": d.kind,
                "layout": d.layout,
                "submission": d.submission_reference,
                "labels": [
                    {
                        "field": label.field,
                        "value": label.value,
                        "page": label.page,
                        "cell": label.cell,
                        "text": label.text,
                    }
                    for label in d.labels
                ],
            }
            for d in email.documents
        ],
    }


def _text(entries: list[dict[str, Any]]) -> str:
    """The file's text: the order of the keys is part of it."""
    return json.dumps(entries, indent=2) + "\n"


def test_an_email_with_two_submissions_serializes_each_document_under_its_own() -> None:
    entry = COMBINED.answer_key_entry()
    assert list(entry) == EMAIL_KEYS
    assert entry == _by_hand(COMBINED)
    assert _text([entry]) == _text([_by_hand(COMBINED)])
    assert entry["expected"] == "new_submission"
    assert entry["submissions"] == COMBINED.submission_references
    assert len(set(entry["submissions"])) == 2
    # Every document says which of the two submissions it belongs to, and both have some.
    assert {d["submission"] for d in entry["documents"]} == set(entry["submissions"])
    for document in entry["documents"]:
        assert list(document) == DOCUMENT_KEYS
        assert document["labels"] and all(list(x) == LABEL_KEYS for x in document["labels"])


def test_changing_an_entry_leaves_the_email_as_it_was() -> None:
    # On a copy of its own, so that a failure here cannot reach the emails the other tests read.
    email = COMBINED.model_copy(deep=True)
    entry = email.answer_key_entry()
    entry["submissions"].append("changed")
    entry["documents"].clear()
    assert email.submission_references == COMBINED.submission_references
    assert len(email.documents) == len(COMBINED.documents)
    assert email.answer_key_entry() == _by_hand(COMBINED)


def test_an_email_that_is_not_a_submission_has_an_entry_with_no_submissions() -> None:
    unrelated = next(e for e in INBOX if e.expected == "unrelated")
    entry = unrelated.answer_key_entry()
    assert list(entry) == EMAIL_KEYS
    assert entry == _by_hand(unrelated)
    assert entry["submissions"] == []


def test_the_sample_inbox_writes_its_entries_as_they_are(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("sys.argv", ["uw-synth-docs", "--out", str(tmp_path)])
    cli.docs_main()
    assert (tmp_path / "answer_key.json").read_text() == _text([_by_hand(e) for e in INBOX])
    assert sorted(p.name for p in tmp_path.glob("*.eml")) == sorted(e.filename for e in INBOX)
