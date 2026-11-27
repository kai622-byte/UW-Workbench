"""A finding's sides, checked by code (depth contract 17, A12).

Every side is resolved against what this run was given through a tool and nothing else.
A quote is checked against its page by the check there is (`app.intake.checks`), not a
second one. A value on a side that is a fact is read by code from the fact; on a side
that is an earlier value, an outside finding, a grade or a loss total, from what the
record held when the run was given it; on a side that is a quote, it must be in the
quote. A side that fails is "source not found", and the finding is the weakest of its
sides: kept, shown apart, counting for nothing.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy.orm import Session

from app.agent.ledger import Ledger
from app.enums import Evidence
from app.extraction.interface import ExtractedValue, PageText, StoredDocument
from app.intake import checks
from app.models import Fact

# Weakest first: the finding takes the first of these any side has.
_ORDER = (Evidence.NOT_FOUND, Evidence.UNEVIDENCED, Evidence.VERIFIED)

# Fewer characters than this (case and spacing aside) cannot say where words come from.
MIN_QUOTE_CHARS = 8

PREMIUM_FIELD = "underlying_policy.premium"
_PREMIUM_PATH = re.compile(r"^underlying\[\d+\]\.premium$")


@dataclass
class Side:
    """A side as stored on the finding (`agent_finding.sides`)."""

    label: str
    value: Any
    source: dict[str, Any]
    evidence: Evidence
    why: str | None = None

    def stored(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "value": _plain(self.value),
            "source": self.source,
            "evidence": str(self.evidence),
            **({"why": self.why} if self.why else {}),
        }


def _plain(value: Any) -> Any:
    """A value as JSON holds it: money and other decimals as strings (never floats), dates
    as ISO dates, so a side citing a loss's paid figure or date of loss can be stored."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


def weakest(evidences: list[Evidence]) -> Evidence:
    for evidence in _ORDER:
        if evidence in evidences:
            return evidence
    return Evidence.UNEVIDENCED


def long_enough(quote: str) -> bool:
    return len(checks._squash(quote)) >= MIN_QUOTE_CHARS


def quote_on_page(page_text: str, quote: str) -> bool:
    """The check there is: case and spacing aside, the quote is on the page."""
    stored = StoredDocument(
        id=uuid.uuid4(),
        filename="page.txt",
        content_type="text/plain",
        sha256=hashlib.sha256(page_text.encode()).hexdigest(),
        data=b"",
        pages=[PageText(number=1, text=page_text)],
    )
    verdict = checks._Evidence(stored).verify(
        ExtractedValue(field="agent", value=None, page=1, quote=quote)
    )
    return verdict == Evidence.VERIFIED


def value_in_quote(value: Any, quote: str) -> bool:
    """A number or a date must be printed in the quote as that number or date (the same
    test intake uses); other words must appear in it, case and spacing aside."""
    if value is None or value == "":
        return True
    if isinstance(value, bool):
        value = "yes" if value else "no"
    for kind, parse in (("money", _decimal), ("date", _date)):
        parsed = parse(value)
        if parsed is not None:
            shown = checks._quote_shows(kind, parsed, quote)
            if shown is not None:
                return shown
    # Whole words only: "no" is not in "known".
    spaced = " ".join(quote.lower().split())
    wanted = " ".join(str(value).lower().split())
    return re.search(rf"(?<!\w){re.escape(wanted)}(?!\w)", spaced) is not None


def _decimal(value: Any) -> Decimal | None:
    if isinstance(value, int | float | Decimal):
        return Decimal(str(value))
    if isinstance(value, str):
        cleaned = value.strip().replace(",", "").replace("$", "")
        if re.fullmatch(r"-?\d+(\.\d+)?", cleaned):
            try:
                return Decimal(cleaned)
            except InvalidOperation:
                return None
    return None


def _date(value: Any) -> date | None:
    if isinstance(value, date):
        return value
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value.strip()):
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            return None
    return None


def check_side(
    db: Session, organisation_id: uuid.UUID, ledger: Ledger, given: dict[str, Any]
) -> Side:
    """One side as the agent gave it, resolved and checked."""
    label = str(given.get("label") or "").strip() or "A source"
    value = given.get("value")
    reference = str(given.get("reference") or "").strip().upper()
    document = str(given.get("document") or "").strip().upper()
    quote = given.get("quote")
    if reference:
        return _from_reference(
            db, organisation_id, ledger, label, value, reference, given.get("part")
        )
    if document:
        return _from_page(ledger, label, value, document, given.get("page"), quote)
    return Side(label, value, {"kind": "none"}, Evidence.UNEVIDENCED, "No source was named")


def _from_page(ledger: Ledger, label: str, value: Any, ref: str, page: Any, quote: Any) -> Side:
    try:
        number = int(page)
    except (TypeError, ValueError):
        number = 0
    served = ledger.get(ref)
    source = {
        "kind": "page",
        "document": ref,
        "document_id": str(served.record_id) if served and served.record_id else None,
        "document_name": served.label if served else None,
        "email": bool(served and served.kind == "document" and served.record_id is None),
        "page": number or None,
        "quote": quote,
    }
    if not quote or not str(quote).strip():
        return Side(label, value, source, Evidence.UNEVIDENCED, "No words were quoted")
    if not long_enough(str(quote)):
        return Side(label, value, source, Evidence.NOT_FOUND, "Too few words quoted to tell")
    if served is None or served.kind != "document":
        return Side(
            label, value, source, Evidence.NOT_FOUND, f"No document {ref} was given to this run"
        )
    text = ledger.pages.get((ref, number))
    if text is None:
        return Side(
            label,
            value,
            source,
            Evidence.NOT_FOUND,
            f"Page {number} of {ref} was not read in this run",
        )
    if not quote_on_page(text, str(quote)):
        return Side(
            label, value, source, Evidence.NOT_FOUND, f"The words are not on page {number} of {ref}"
        )
    if not value_in_quote(value, str(quote)):
        return Side(
            label, value, source, Evidence.NOT_FOUND, "The value is not in the quoted words"
        )
    return Side(label, value, source, Evidence.VERIFIED)


def _from_reference(
    db: Session,
    organisation_id: uuid.UUID,
    ledger: Ledger,
    label: str,
    value: Any,
    ref: str,
    part: Any,
) -> Side:
    served = ledger.get(ref)
    if served is None:
        return Side(
            label,
            value,
            {"kind": "reference", "reference": ref},
            Evidence.NOT_FOUND,
            f"Nothing called {ref} was given to this run",
        )
    if served.kind == "document":
        return Side(
            label,
            value,
            {"kind": "page", "document": ref},
            Evidence.NOT_FOUND,
            "A document is cited by its page and the words quoted from it",
        )
    source: dict[str, Any] = {"kind": served.kind, "reference": ref, "label": served.label}
    if served.record_id is not None:
        source["record_id"] = str(served.record_id)
    for key in ("synthetic", "source", "field", "subject_type", "earlier_submission_id"):
        if key in served.extra:
            source[key] = served.extra[key]
    held = served.value
    if served.extra.get("hidden"):
        return Side(label, None, source, Evidence.NOT_FOUND, f"{ref} was hidden by a person")
    checked = served.extra.get("evidence")
    if checked is not None and checked != Evidence.VERIFIED:
        return Side(label, None, source, Evidence.NOT_FOUND, f"The words of {ref} did not check")
    if served.kind == "fact":
        fact = db.get(Fact, served.record_id)
        if fact is None or fact.organisation_id != organisation_id:
            return Side(
                label, None, source, Evidence.NOT_FOUND, f"The fact {ref} is no longer held"
            )
        # The value the run was given, never one it did not see. Changed since: said, and
        # the finding is out of date from the start (A16).
        if fact.value != held:
            source["changed_since_read"] = True
        source["status"] = str(fact.status)
        if fact.document_id is not None:
            # Where the screen leads: the page the fact was read from.
            source["document_id"] = str(fact.document_id)
            source["page"] = fact.page
    if served.kind == "loss" and served.record_id is not None:
        from app.agent import loss_values  # the reading tools import this module

        subject = served.extra.get("subject_type")
        now = loss_values.held_now(db, organisation_id, subject, served.record_id)
        if now is None:
            what = "claim" if subject == "loss" else "loss run period"
            return Side(
                label, None, source, Evidence.NOT_FOUND, f"The {what} {ref} is no longer held"
            )
        # As for a fact: the values the run was given stand, and a change since is said.
        if now != held:
            source["changed_since_read"] = True
    if isinstance(held, dict):
        key = str(part or "").strip()
        if key not in held:
            return Side(
                label,
                None,
                source,
                Evidence.NOT_FOUND,
                f"{ref} holds {', '.join(held)}; name the one meant as its part",
            )
        source["part"] = key
        held = held[key]
    # The value is code's, read from the record, never the model's.
    return Side(label, held, source, Evidence.VERIFIED)


def is_premium_finding(field: str | None, sides: list[Side]) -> bool:
    """A finding about the premium of a policy under an excess line: its field, or one of
    its sides is that fact (A5). The screen says "as the submission reports it"."""
    if field and (field == PREMIUM_FIELD or _PREMIUM_PATH.match(field)):
        return True
    return any(side.source.get("field") == PREMIUM_FIELD for side in sides)
