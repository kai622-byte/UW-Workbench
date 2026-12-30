"""The model-backed steps of intake that are not extraction: reading the email,
classifying each document, and the judging pass on critical fields.

Each is one call through `app.llm`. Each has a safeguard in code: an uncertain
reading or classification goes to the intake queue, and a judge's disagreement
goes to a person. Nothing is dropped silently.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from app import llm
from app.enums import DocumentType, EmailKind, Line
from app.extraction import fields
from app.extraction.interface import StoredDocument
from app.intake.checks import CheckedValue, Finding

# 5: each line's expiring premium, as the email states it (depth contract T7).
EMAIL_PROMPT_VERSION = "email-read-5"
CLASSIFY_PROMPT_VERSION = "document-classify-2"  # schedules and the broker of record letter
JUDGE_PROMPT_VERSION = "judge-critical-1"

EMAIL_MIN_CONFIDENCE = 0.7
CLASSIFY_MIN_CONFIDENCE = 0.6
JUDGED_CONFIDENCE = Decimal("0.400")

_LINES = [line.value for line in Line]

EMAIL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": ["new_submission", "follow_up", "unrelated"]},
        "confidence": {"type": "number"},
        "reason": {"type": "string"},
        "submissions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "insured_name": {"type": "string"},
                    "lines": {"type": "array", "items": {"type": "string", "enum": _LINES}},
                    "effective_date": {"type": "string"},
                    "attachments": {"type": "array", "items": {"type": "string"}},
                    "existing_reference": {"type": "string"},
                    "expiring_premiums": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "line": {"type": "string", "enum": _LINES},
                                "amount": {"type": "string"},
                            },
                            "required": ["line", "amount"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": [
                    "insured_name",
                    "lines",
                    "effective_date",
                    "attachments",
                    "existing_reference",
                    "expiring_premiums",
                ],
                "additionalProperties": False,
            },
        },
    },
    "required": ["kind", "confidence", "reason", "submissions"],
    "additionalProperties": False,
}

EMAIL_SYSTEM = """You sort the email that arrives in an insurer's submissions inbox. Brokers \
send new commercial insurance submissions there, follow up on ones they sent earlier, and \
sometimes send things that are not submissions at all.

Decide what the email is:

- new_submission: the broker is asking for terms on an account that is not in the list of \
open submissions.
- follow_up: the email adds to, corrects or asks about a submission already in the list of \
open submissions (for example a late loss run, an answer to a question, a changed date).
- unrelated: anything else: newsletters, marketing, out-of-office replies, misdirected mail.

Then list the submissions the email concerns, one entry per insured. One email can carry \
several separate submissions; give each its own entry. For each entry:

- insured_name: the insured's legal name as the email or its attachments give it.
- lines: the lines of business asked for, from: general_liability, commercial_auto, \
workers_compensation, excess, property.
- effective_date: the requested effective date as YYYY-MM-DD, or "" if not stated.
- attachments: the file names, exactly as listed, that belong to this insured.
- existing_reference: for a follow-up, the reference of the open submission it belongs to, \
copied from the list; otherwise "".
- expiring_premiums: for each line whose expiring (current) premium the email states, the \
line and the amount as written, with its currency sign, separators, decimal point and any \
minus sign or brackets ("$58,000", "$1,234.50", "($500)"); an empty list when the email \
states none. Never work one out, add lines up or guess.

How to tell a follow-up from a new submission when the email is not a reply in the same \
thread (many arrive forwarded to this inbox, which loses the thread):

- It is about the same insured as an open submission: the same business, allowing for \
small differences in how the name is written (Inc. or LLC, "and" or "&", abbreviations).
- The effective date matches, or at least the policy year does. The same insured with an \
effective date a year later is next year's renewal: a new submission, not a follow-up.
- It arrives close in time to the submission's earlier emails: days or weeks, not months. \
Each open submission is listed with its broker and the dates its emails arrived; this \
email's date is given too. A long gap makes a follow-up less likely, not impossible.
- An email forwarded to this inbox shows the original sender and date in its text; judge \
by those, not by who forwarded it.

For an unrelated email return no entries. Give your confidence in the kind from 0 to 1, and \
one sentence of reason. If you cannot tell which open submission a follow-up belongs to, say \
so in the reason and lower your confidence; do not guess."""

CLASSIFY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "type": {
            "type": "string",
            "enum": [
                "application",
                "statement_of_values",
                "loss_run",
                "named_insured_schedule",
                "vehicle_schedule",
                "broker_of_record_letter",
                "other",
            ],
        },
        "confidence": {"type": "number"},
        "reason": {"type": "string"},
    },
    "required": ["type", "confidence", "reason"],
    "additionalProperties": False,
}

CLASSIFY_SYSTEM = """You classify documents attached to commercial insurance submissions. \
You are given a file name and the text of its first pages or sheets. Choose one type:

- application: the insured's application for coverage: who they are, what they do, what \
coverage they want.
- statement_of_values: a schedule of locations and buildings with their insured values.
- loss_run: a carrier's report of past claims, with paid and reserved amounts.
- named_insured_schedule: a list of the organisations to be named on the policy (the \
insured's subsidiaries, affiliates and trading names), with how each is related.
- vehicle_schedule: a list of vehicles by identification number (VIN), with model years.
- broker_of_record_letter: a letter from the insured appointing a broker as its broker of \
record, on the insured's letterhead and signed.
- other: anything else (photos, brochures, financial statements, cover letters).

Judge by the content, not the file name. Give your confidence from 0 to 1 and one sentence \
of reason."""

JUDGE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "verdicts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "field": {"type": "string"},
                    "agrees": {"type": "boolean"},
                    "correct_value": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["field", "agrees", "correct_value", "reason"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["verdicts"],
    "additionalProperties": False,
}

JUDGE_SYSTEM = """You are the second reader on an insurance submission. Another process has \
already read values out of the attached document. For the values listed, the ones that drive \
the underwriting decision, check each against the document yourself and say whether you agree.

You are also given the broker's covering email as context. Use it to understand the \
document, but judge each value by what the document itself says.

For each listed field return:

- field: the path exactly as given.
- agrees: true if the document states that value (formatting aside: "$1,250,000" and \
1250000 agree; "03/15/2027" and 2027-03-15 agree), false if it states something else or does \
not state it.
- correct_value: when you disagree, what the document says, normalised the same way (dates \
as YYYY-MM-DD, amounts as plain numbers); "" when you agree or the document does not say.
- reason: when you disagree, one sentence; "" when you agree.

Totals are stated totals: compare with the figure printed, do not add anything up."""


@dataclass
class EmailReading:
    kind: EmailKind
    confidence: float
    reason: str
    submissions: list[dict[str, Any]]
    model: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "by": "model",
            "model": self.model,
            "prompt_version": EMAIL_PROMPT_VERSION,
            "kind": self.kind.value,
            "confidence": self.confidence,
            "reason": self.reason,
            "submissions": self.submissions,
        }


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit] + "\n[...]"


def read_email(
    *,
    sender: str,
    received: str,
    forwarded_by: str | None = None,
    subject: str,
    body: str,
    attachments: list[tuple[str, str]],
    open_submissions: list[dict[str, Any]],
) -> EmailReading:
    """One call: what kind of email this is and which submissions it carries.
    `attachments` are (file name, start of the text). Raises llm.ModelUnavailable."""
    listed = "\n".join(
        f"- {s['reference']}: {s['insured_name']}, effective {s['effective_date'] or 'unknown'}"
        f", broker {s.get('broker') or 'unknown'}"
        f", emails received {s.get('first_email') or 'unknown'}"
        + (
            f" to {s['last_email']}"
            if s.get("last_email") not in (None, s.get("first_email"))
            else ""
        )
        for s in open_submissions
    )
    files = "\n\n".join(
        f"Attachment {name!r}, starts:\n{_clip(text, 1200)}" for name, text in attachments
    )
    reply = llm.get_client().structured(
        task="email.read",
        prompt_version=EMAIL_PROMPT_VERSION,
        system=EMAIL_SYSTEM,
        parts=[
            llm.Part.of_text(
                f"Open submissions:\n{listed or '(none)'}\n\n"
                f"From: {sender}\n"
                + (f"Forwarded to the inbox by: {forwarded_by}\n" if forwarded_by else "")
                + f"Received: {received}\nSubject: {subject}\n\n{_clip(body, 8000)}\n\n"
                f"{files or '(no attachments)'}"
            )
        ],
        schema=EMAIL_SCHEMA,
        max_tokens=4000,
    )
    data = reply.data
    return EmailReading(
        kind=EmailKind(data["kind"]),
        confidence=float(data.get("confidence", 0)),
        reason=str(data.get("reason", "")),
        submissions=list(data.get("submissions", [])),
        model=reply.model,
    )


def classify_document(filename: str, pages: list[str]) -> dict[str, Any]:
    """One call per document. Returns the classification record stored on the document.
    Raises llm.ModelUnavailable."""
    text = "\n\n".join(f"[page or sheet {n}]\n{page}" for n, page in enumerate(pages[:3], start=1))
    reply = llm.get_client().structured(
        task="document.classify",
        prompt_version=CLASSIFY_PROMPT_VERSION,
        system=CLASSIFY_SYSTEM,
        parts=[llm.Part.of_text(f"File name: {filename}\n\n{_clip(text, 6000) or '(no text)'}")],
        schema=CLASSIFY_SCHEMA,
        max_tokens=1000,
    )
    return {
        "by": "model",
        "model": reply.model,
        "prompt_version": CLASSIFY_PROMPT_VERSION,
        "type": str(reply.data["type"]),
        "confidence": float(reply.data.get("confidence", 0)),
        "reason": str(reply.data.get("reason", "")),
    }


def judge(
    document: StoredDocument,
    kind: DocumentType,
    values: list[CheckedValue],
    email_body: str | None,
) -> list[Finding]:
    """The independent second reading of the fields that matter most. Flags each
    disagreement on the value and returns the findings. Never changes a value."""
    critical = [v for v in values if v.path.spec.critical]
    if not critical:
        return []
    listed = "\n".join(f"- {v.path.text} = {fields.to_json(v.value)}" for v in critical)
    parts = []
    if document.is_pdf:
        parts.append(llm.Part.of_pdf(document.data))
        shown = ""
    else:
        shown = "Document text:\n" + "\n\n".join(
            f"[sheet {p.number}]\n{p.text}" for p in document.pages
        )
    parts.append(
        llm.Part.of_text(
            f"File name: {document.filename}\n{shown}\n\n"
            f"Broker's email:\n{_clip(email_body or '(not available)', 4000)}\n\n"
            f"Values to check:\n{listed}"
        )
    )
    try:
        reply = llm.get_client().structured(
            task="judge.critical",
            prompt_version=JUDGE_PROMPT_VERSION,
            system=JUDGE_SYSTEM,
            parts=parts,
            schema=JUDGE_SCHEMA,
            max_tokens=8000,
        )
    except llm.ModelUnavailable as exc:
        return [
            Finding(
                "judge_not_run",
                "warning",
                f"The second reading of critical fields was not run: {exc}",
                [v.path.text for v in critical],
            )
        ]
    except llm.ModelError as exc:
        return [Finding("judge_not_run", "warning", f"The second reading failed: {exc}")]

    by_path = {v.path.text: v for v in critical}
    findings: list[Finding] = []
    for verdict in reply.data.get("verdicts", []):
        checked = by_path.get(str(verdict.get("field", "")))
        if checked is None or verdict.get("agrees", True):
            continue
        other = str(verdict.get("correct_value", "")).strip()
        # A disagreement that normalises to the same value is not one.
        if other:
            try:
                if fields.same(
                    checked.path.spec, fields.coerce(checked.path.spec, other), checked.value
                ):
                    continue
            except ValueError:
                pass
        reason = str(verdict.get("reason", "")).strip()
        message = (
            f"A second reading disagrees on {checked.path.spec.label.lower()}: "
            + (f"it reads {other}" if other else "it does not find this value")
            + (f" ({reason})" if reason else "")
        )
        doubt_again(checked, message)
        findings.append(Finding("judge_disagrees", "error", message, [checked.path.text]))
    return findings


def doubt_again(checked: CheckedValue, message: str) -> None:
    checked.flags.append(message)
    checked.confidence = min(checked.confidence, JUDGED_CONFIDENCE)
