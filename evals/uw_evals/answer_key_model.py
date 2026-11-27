"""A stand-in for the language model that answers from the answer key.

For tests and local demonstrations only. It lets the whole pipeline run with
no API key: it "reads" a synthetic document by looking up the labels the
renderer recorded for it. Its answers are right by construction, so nothing it
produces is a measure of extraction quality, and it is never used by the
accuracy report.

`tamper` lets a test corrupt an answer to prove that a check catches it.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from typing import Any

from app.extraction import fields, sheets
from app.llm import Part, Reply
from openpyxl.utils import get_column_letter
from uw_synth.documents import RenderedDocument, RenderedEmail
from uw_synth.documents.loss_run import _HEADINGS as LOSS_HEADINGS
from uw_synth.documents.schedules import SHEET_HEADINGS as SCHEDULE_HEADINGS
from uw_synth.documents.sov import _COLUMNS as SOV_COLUMNS
from uw_synth.models import Dataset

MODEL = "answer-key-stand-in"

Tamper = Callable[[str, dict[str, Any]], dict[str, Any]]

# What the renderer's spreadsheet headings mean, including the columns only totals use.
_HEADING_FIELDS: dict[str, str] = {
    **{heading: name for layout in LOSS_HEADINGS.values() for name, heading in layout.items()},
    **{h: column[0] for column in SOV_COLUMNS for h in column[2:]},
    # The schedules of named insureds and of vehicles (generator 0.6.0).
    **SCHEDULE_HEADINGS,
    "Incurred": "total_incurred",
    "Total Incurred": "total_incurred",
    "TIV": "total_insured_value",
    "Total TIV": "total_insured_value",
}


def _text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return ",".join(str(v) for v in value)
    return str(value)


class AnswerKeyModel:
    def __init__(
        self, dataset: Dataset, emails: list[RenderedEmail], tamper: Tamper | None = None
    ) -> None:
        self._dataset = dataset
        self._emails = {self._subject_key(e): e for e in emails}
        self._documents: dict[str, RenderedDocument] = {}
        for email in emails:
            for document in email.documents:
                self._documents[hashlib.sha256(document.data).hexdigest()] = document
                self._documents[document.filename] = document
        self._tamper = tamper
        self.calls: list[str] = []

    @property
    def model(self) -> str:
        return MODEL

    @staticmethod
    def _subject_key(email: RenderedEmail) -> str:
        import email as email_package
        from email import policy

        message = email_package.message_from_bytes(email.data, policy=policy.default)
        return str(message["Subject"]).strip()

    def structured(
        self,
        *,
        task: str,
        prompt_version: str,
        system: str,
        parts: list[Part],
        schema: dict[str, Any],
        max_tokens: int = 16000,
    ) -> Reply:
        self.calls.append(task)
        text = "\n".join(p.text for p in parts if p.kind == "text")
        if task.startswith("extract."):
            data = self._extract(parts)
        elif task == "spreadsheet.map":
            data = self._map(self._by_filename(text))
        elif task == "spreadsheet.cells":
            data = self._cells(self._by_filename(text))
        elif task == "document.classify":
            data = self._classify(text)
        elif task == "email.read":
            data = self._read(text)
        elif task == "judge.critical":
            data = self._judge(parts, text)
        else:
            raise AssertionError(f"unexpected task {task}")
        if self._tamper is not None:
            data = self._tamper(task, data)
        return Reply(data=data, model=MODEL, usage={})

    # -- documents ---------------------------------------------------------------

    def _by_filename(self, text: str) -> RenderedDocument | None:
        match = re.search(r"File name: (\S+?)[.]?(?:\s|$)", text)
        name = match.group(1) if match else ""
        return self._documents.get(name) or self._documents.get(name.rstrip("."))

    def _by_content(self, parts: list[Part]) -> RenderedDocument | None:
        for part in parts:
            if part.kind == "pdf":
                return self._documents.get(hashlib.sha256(part.data).hexdigest())
        return None

    def _extract(self, parts: list[Part]) -> dict[str, Any]:
        document = self._by_content(parts)
        if document is None:
            return {"values": []}
        return {
            "values": [
                {
                    "field": label.field,
                    "value": _text(label.value),
                    "page": label.page,
                    "quote": label.text,
                    "confidence": 0.97,
                }
                for label in document.labels
            ]
        }

    def _map(self, document: RenderedDocument | None) -> dict[str, Any]:
        if document is None:
            return {"tables": [], "cells": []}
        workbook = sheets.open_workbook(document.data)
        tables = []
        for sheet in workbook.worksheets:
            for number, row in enumerate(sheet.iter_rows(max_row=12, values_only=True), start=1):
                columns = [
                    {"column": get_column_letter(i), "field": _HEADING_FIELDS[str(value)]}
                    for i, value in enumerate(row, start=1)
                    if str(value) in _HEADING_FIELDS
                ]
                if len(columns) >= 3:
                    tables.append({"sheet": sheet.title, "header_row": number, "columns": columns})
                    break
        cells = []
        for label in document.labels:
            path = fields.parse_path(label.field)
            if path and not path.group.repeated and path.spec.type in ("text", "date"):
                sheet_name, _, address = (label.cell or "").rpartition("!")
                cells.append({"field": label.field, "sheet": sheet_name, "cell": address})
        return {"tables": tables, "cells": cells}

    def _cells(self, document: RenderedDocument | None) -> dict[str, Any]:
        cells = []
        for label in document.labels if document else []:
            sheet_name, _, address = (label.cell or "").rpartition("!")
            if sheet_name:
                cells.append({"field": label.field, "sheet": sheet_name, "cell": address})
        return {"cells": cells}

    def _classify(self, text: str) -> dict[str, Any]:
        document = self._by_filename(text)
        if document is None:
            return {"type": "other", "confidence": 0.9, "reason": "Not a submission document"}
        return {
            "type": document.kind,
            "confidence": 0.98,
            "reason": f"The content is a {document.kind.replace('_', ' ')}",
        }

    def _judge(self, parts: list[Part], text: str) -> dict[str, Any]:
        document = self._by_content(parts) or self._by_filename(text)
        truth = {label.field: label.value for label in document.labels} if document else {}
        verdicts = []
        listed = text.split("Values to check:", 1)[-1]
        for path_text, value in re.findall(r"^- (\S+) = (.*)$", listed, flags=re.MULTILINE):
            path = fields.parse_path(path_text)
            agrees = True
            correct = ""
            if path is not None and path_text in truth:
                expected = fields.coerce(path.spec, truth[path_text])
                try:
                    agrees = fields.same(path.spec, fields.coerce(path.spec, value), expected)
                except ValueError:
                    agrees = False
                correct = "" if agrees else str(fields.to_json(expected))
            verdicts.append(
                {
                    "field": path_text,
                    "agrees": agrees,
                    "correct_value": correct,
                    "reason": "" if agrees else "The document states a different value",
                }
            )
        return {"verdicts": verdicts}

    # -- emails ------------------------------------------------------------------

    def _read(self, text: str) -> dict[str, Any]:
        match = re.search(r"^Subject: (.*)$", text, flags=re.MULTILINE)
        email = self._emails.get(match.group(1).strip() if match else "")
        if email is None:
            return {"kind": "unrelated", "confidence": 0.4, "reason": "Unknown", "submissions": []}
        submissions = []
        for reference in email.submission_references:
            truth = next(s for s in self._dataset.submissions if s.reference == reference)
            insured = next(i for i in self._dataset.insureds if i.id == truth.insured_id)
            existing = ""
            if email.expected == "follow_up":
                listed = re.search(
                    rf"^- (\S+): {re.escape(insured.legal_name)},", text, flags=re.MULTILINE
                )
                existing = listed.group(1) if listed else ""
            submissions.append(
                {
                    "insured_name": insured.legal_name,
                    "lines": list(truth.lines),
                    "effective_date": truth.effective_date.isoformat(),
                    "attachments": [
                        d.filename for d in email.documents if d.submission_reference == reference
                    ],
                    "existing_reference": existing,
                    "expiring_premiums": [
                        {"line": line, "amount": str(block.expiring_premium)}
                        for line in truth.lines
                        if (block := getattr(truth.requested_coverage, line)) is not None
                        and block.expiring_premium is not None
                    ],
                }
            )
        return {
            "kind": email.expected,
            "confidence": 0.96,
            "reason": f"The email is a {email.expected.replace('_', ' ')}",
            "submissions": submissions,
        }
