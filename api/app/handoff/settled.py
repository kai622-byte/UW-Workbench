"""What stands above the hand-off button, and what the click settles of it (depth
contract 15, F3).

The log's entry names what was settled without a value, a place or the name of a paper: those
go when a person deletes the email they came with, and an entry of the log does not. So it is
made of closed words only (`OpenWarning.logged`, else the kind), never of a warning's sentence.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clearance import sanctions
from app.clearance import shapes as clearance
from app.enums import ClearanceKind, DecisionKind, FindingStatus, SanctionsResolution
from app.guide.flags import red_to_confirm
from app.handoff import endorsements
from app.handoff.schemas import OpenWarning
from app.intake import notes
from app.models import ClearanceFinding, Submission, User
from app.rules.catalogue import BY_KEY as CATALOGUE
from app.tick import standing
from app.tick.returned import when

# In the order in which they are made on a file.
_AFTER = {
    DecisionKind.CLEARANCE: "after clearance",
    DecisionKind.TRIAGE: "after triage",
    DecisionKind.LINE_DROPPED: "after a line was dropped",
    DecisionKind.ENDORSEMENT_SELECTION: "after the endorsements were recommended",
    DecisionKind.HAND_OFF: "after the last hand-off",
}

_REMOVED = {"premises": "A premises was removed", "building": "A building was removed"}

RUN_AGAIN = "“Run the recommendations again”, at the top of this page, uses the new value."
FOLLOW_UP = "A follow-up to the broker is ready to copy. The request stays open after the hand-off."


def _sentence(words: str) -> str:
    """Ends with one full stop, also after a name that has its own ("Inc.")."""
    return f"{words.rstrip('.')}."


def _match(db: Session, file: Submission, message: str) -> OpenWarning:
    """An open match holds the hand-off, and says so itself; a confirmed one does not."""
    text, decided = _sentence(message), {m.resolution for m in sanctions.matches(db, file)}
    if None not in decided and SanctionsResolution.CONFIRMED_MATCH in decided:
        text += " This stays open after the hand-off."
    return OpenWarning(code=sanctions.ATTENTION, text=text, stays="clearance")


def _flags(db: Session, file: Submission, user: User) -> list[OpenWarning]:
    """In the words clearance has for this reader: they may not know the other insured."""
    rows = db.scalars(
        select(ClearanceFinding)
        .where(
            ClearanceFinding.organisation_id == file.organisation_id,
            ClearanceFinding.submission_id == file.id,
            ClearanceFinding.status == FindingStatus.OPEN,
        )
        .order_by(ClearanceFinding.created_at, ClearanceFinding.id)
    )
    found = []
    for flag in rows:
        item = clearance.item(db, user, flag, file)
        what = item.why
        if flag.kind == ClearanceKind.SAME_INSURED and item.other_insured:
            what = f"possibly the same insured as {item.other_insured.legal_name}"
        text = (
            f"Clearance flag: {_sentence(what[0].lower() + what[1:])}"
            " After the hand-off it can no longer be resolved."
        )
        found.append(OpenWarning(code="clearance_flag", text=text, stays="clearance"))
    return found


def _value(changes: list[tuple[DecisionKind, dict[str, Any]]]) -> OpenWarning:
    """One line for a value, however many decisions read it, and for the last change of one
    that stands in several places. Clearance and triage run again by themselves after a change,
    so theirs can be a value between: a decision that read an earlier one goes before."""
    place = max((change for _, change in changes), key=when)["subject_id"]
    here = {decision: change for decision, change in changes if change["subject_id"] == place}
    read = [here[decision] for decision in _AFTER if decision in here]
    change = next((c for c in read if c.get("read", c["was"]) != c["was"]), read[0])
    after = [words for decision, words in _AFTER.items() if decision in dict(changes)]
    changed = f"changed {' and '.join(after)}"
    text = f"{changed.capitalize()}."
    if DecisionKind.ENDORSEMENT_SELECTION in dict(changes):
        text += f" {RUN_AGAIN}"
    return OpenWarning(
        code="decision_may_not_hold",
        fields=[change["field"]],
        text=text,
        label=change["label"],
        was=change.get("read", change["was"]),
        now=change["now"],
        logged=f"{change['label']} {changed}",
    )


def _closed(fields: Any = (), decision: Any = None, removed: Any = None, **_: Any) -> str:
    """Of a decision's warning that holds no change: what went or which field changed."""
    names = [CATALOGUE[f].label for f in fields if f in CATALOGUE]
    what = _REMOVED.get(removed) or (f"{' and '.join(names)} changed" if names else "")
    return f"{what} {_AFTER[decision]}" if what and decision in _AFTER else ""


def warnings(db: Session, file: Submission, user: User) -> list[OpenWarning]:
    """In the order a person reads them, first what stays open after the hand-off."""
    stays: list[OpenWarning] = []
    values: dict[str, list[tuple[DecisionKind, dict[str, Any]]]] = defaultdict(list)
    rest: list[OpenWarning] = []
    for note in notes.of(db, file):
        # That rules wait for approval stands at the top of the page, before and after the click.
        if note.get("settled") or note["code"] == endorsements.WAITING:
            continue
        if note["code"] == sanctions.ATTENTION:
            stays.append(_match(db, file, note["message"]))
        elif note.get("changed"):
            for change in note["changed"]:
                values[change["field"]].append((DecisionKind(note["decision"]), change))
        else:
            fields = note.get("fields") or []
            text, logged = note["message"], _closed(**note)
            rest.append(OpenWarning(code=note["code"], fields=fields, text=text, logged=logged))
    stays += _flags(db, file, user)
    if standing.follow_up_ready(db, user, file):
        stays.append(OpenWarning(code="follow_up", text=FOLLOW_UP, stays="drafts"))
    if red := red_to_confirm(db, file.organisation_id, [file]).get(file.id):
        flags = "1 red flag is" if red[0] == 1 else f"{red[0]} red flags are"
        text = f"{flags} not confirmed"
        rest.append(OpenWarning(code="red_flag", text=f"{text}.", logged=text))
    return [*stays, *map(_value, values.values()), *rest]


def entry(found: list[OpenWarning]) -> list[dict[str, Any]]:
    """What the log keeps of those the hand-off settles."""
    kept = []
    for line in (line for line in found if not line.stays):
        words = line.logged or line.code.replace("_", " ").capitalize()
        known = {} if line.label else {"same": notes.same(line.text)}
        kept.append({"code": line.code, "text": words, **known})
    return kept
