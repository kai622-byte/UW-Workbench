"""Drafts to copy (depth contract 4.2, `draft`; design decision 17): text for a person to
copy into their own mail. **Nothing is sent**: there is no send button, no way to send and
no sent time. The one working action is copy, which records `copied_at`.

Templates, written by code from the open ask items (`app.risk.ask`) and, for a decline,
the reason the person logs:

- `missing_information`: every open item;
- `missing_loss_runs`: the loss run years, loss runs not by line and missing loss runs;
- `missing_named_insureds`: the list of named insureds;
- `follow_up`: the items still open, with when they were asked. A person may ask a model
  to word its opening and closing (task `draft.follow_up`); the items are always listed by
  code, and a sentence with a figure, a date or a name the code did not give is dropped.
  The draft then sits inside "Written by AI". The tick writes follow-ups by code only.
- `decline`: states only the reason the person logged, nothing of the workbench's own.

The `indication` template is `m5e-handoff`'s.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity, llm
from app.enums import ActorType, AskItemKind, DraftTemplate, Stage, WrittenBy
from app.models import AskItem, Draft, Organisation, Submission, TickSettings, User
from app.risk import ask

TASK = "draft.follow_up"
PROMPT_VERSION = "follow-up-1"
ACTOR = "drafts"
# The templates this lane writes; `indication` is the hand-off lane's.
TEMPLATES = (
    DraftTemplate.MISSING_INFORMATION,
    DraftTemplate.MISSING_LOSS_RUNS,
    DraftTemplate.MISSING_NAMED_INSUREDS,
    DraftTemplate.FOLLOW_UP,
    DraftTemplate.DECLINE,
    DraftTemplate.INDICATION,  # m5e-handoff: written by `app.handoff.indication`
)
TEMPLATE_WORDS = {
    DraftTemplate.MISSING_INFORMATION: "Missing information",
    DraftTemplate.MISSING_LOSS_RUNS: "Missing loss runs",
    DraftTemplate.MISSING_NAMED_INSUREDS: "Missing list of named insureds",
    DraftTemplate.FOLLOW_UP: "Follow-up",
    DraftTemplate.DECLINE: "Decline",
    DraftTemplate.INDICATION: "Indication",
}
_LOSS_RUN_KINDS = (AskItemKind.LOSS_RUN_YEAR, AskItemKind.LOSS_RUN_BY_LINE)
OPEN_STAGES = (
    Stage.EXTRACTED,
    Stage.CLEARED,
    Stage.TRIAGED,
    Stage.IN_REVIEW,
    Stage.READY_FOR_RATING,
)

SYSTEM = """\
You word the opening and the closing of a short, polite follow-up email from an insurance
underwriter to a broker, asking again for information that is still missing. The list of
what is missing is written separately and is not yours to write.

Write "opening": one or two sentences that say this follows up the earlier request about
the named insured. Write "closing": one sentence thanking the broker.

Rules: plain, courteous, short. Write no figure, no date, no amount, no limit and no name
other than the insured's name as given. Do not list what is missing. Do not promise terms,
a quote, a price or a decision, and do not recommend anything. No markdown.
"""

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"opening": {"type": "string"}, "closing": {"type": "string"}},
    "required": ["opening", "closing"],
    "additionalProperties": False,
}


class Refused(ValueError):
    """Why a draft cannot be written or copied, in words for the person."""


def _items_for_missing(template: DraftTemplate, wanted: list[ask.Missing]) -> list[ask.Missing]:
    """What a template asks for: only what it names is written as an ask item."""
    if template == DraftTemplate.MISSING_LOSS_RUNS:
        return [
            m
            for m in wanted
            if m.kind in _LOSS_RUN_KINDS
            or (m.kind == AskItemKind.DOCUMENT and m.field == "loss_run")
        ]
    if template == DraftTemplate.MISSING_NAMED_INSUREDS:
        return [m for m in wanted if m.kind == AskItemKind.NAMED_INSUREDS]
    return wanted


def _greeting(submission: Submission) -> str:
    producer = submission.producer
    first = (producer.name.split()[0] if producer and producer.name else "").strip()
    return f"Hello {first}," if first else "Hello,"


def _sign(user: User | None) -> str:
    return f"Kind regards,\n{user.name}" if user else "Kind regards,"


def _effective(submission: Submission) -> str:
    day = submission.effective_date
    return f", effective {day.day} {day.strftime('%B %Y')}" if day else ""


def _list(items: list[AskItem], with_dates: bool = False) -> str:
    def line(item: AskItem) -> str:
        asked = (
            f" (asked {item.asked_on.day} {item.asked_on.strftime('%B')})"
            if with_dates and item.asked_on
            else ""
        )
        return f"- {item.label}{asked}"

    return "\n".join(line(i) for i in items)


def body_for(
    template: DraftTemplate,
    submission: Submission,
    items: list[AskItem],
    user: User | None,
    reason: str | None = None,
    opening: str | None = None,
    closing: str | None = None,
) -> str:
    """The draft's text, written by code; `opening` and `closing` replace the code's own
    for a follow-up a model worded."""
    insured = submission.insured.legal_name
    subject = f"Subject: {insured} ({submission.reference})"
    hello = _greeting(submission)
    if template == DraftTemplate.DECLINE:
        return "\n\n".join(
            [
                subject,
                hello,
                f"Thank you for sending us the submission for {insured}{_effective(submission)}. "
                "We will not be offering terms on it.",
                (reason or "").strip(),
                _sign(user),
            ]
        )
    if template == DraftTemplate.FOLLOW_UP:
        first = opening or (
            f"Following up on our earlier request about {insured}: "
            "we are still missing the following."
        )
        last = closing or "Thank you for your help."
        return "\n\n".join(
            [subject, hello, first, _list(items, with_dates=True), last, _sign(user)]
        )
    if template == DraftTemplate.MISSING_NAMED_INSUREDS:
        ask_for = (
            "Could you send the list of every organisation to be covered, how each is related "
            f"to {insured}, and what each does?"
        )
        return "\n\n".join(
            [
                subject,
                hello,
                f"Thank you for the submission for {insured}{_effective(submission)}. {ask_for}",
                _sign(user),
            ]
        )
    lead = (
        "To review it we need the following loss runs:"
        if template == DraftTemplate.MISSING_LOSS_RUNS
        else "To review it we need the following:"
    )
    return "\n\n".join(
        [
            subject,
            hello,
            f"Thank you for the submission for {insured}{_effective(submission)}. {lead}",
            _list(items),
            "Could you send these when you can?",
            _sign(user),
        ]
    )


# -- a model's wording, checked -----------------------------------------------------------

_DIGIT = re.compile(r"\d")
# What a courtesy sentence never says: a date or a day, a figure in words, a promise of
# terms, or a currency.
_NOT_COURTESY = re.compile(
    r"\b(january|february|march|april|may|june|july|august|september|october|november|"
    r"december|monday|tuesday|wednesday|thursday|friday|saturday|sunday|today|tomorrow|"
    r"tonight|yesterday|week|weeks|month|months|year|years|deadline|by|until|before|"
    r"one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|"
    r"hundred|thousand|million|billion|half|percent|quote|quoted|quoting|terms|price|"
    r"pricing|premium|rate|rates|bind|binding|bound|offer|offering|cover|coverage|"
    r"discount|guarantee|guaranteed|approve|approved|accept|accepted|decline|declined)\b",
    re.I,
)
# Words a courtesy sentence may start or greet with.
_ALLOWED_CAPITALS = {"I", "We", "Thank", "Thanks", "Hello", "Following", "Kind", "Please",
                     "Could", "Would", "As", "Just", "Many", "Best", "With", "If", "When",
                     "Our", "This", "Your", "Any", "Hope", "Apologies", "Sorry"}  # fmt: skip


def _kept(sentence: str, insured: str) -> str | None:
    """A model's sentence, or None when it says anything but courtesy: a figure, a date
    or a day, a figure in words, a promise of terms, a currency, or a name the code did not
    give (the insured's name excepted). What it may say is courtesy, never a fact."""
    text = " ".join(sentence.split())
    if not text or len(text) > 300:
        return None
    rest = text.replace(insured, "")
    if _DIGIT.search(rest) or _NOT_COURTESY.search(rest):
        return None
    if any(unicodedata.category(c) == "Sc" for c in rest):
        return None
    capitals = set(re.findall(r"\b[A-Z][\w'\u2019-]*", rest)) - _ALLOWED_CAPITALS
    return None if capitals else text


def _model_wording(submission: Submission, items: list[AskItem],
                   client: llm.ModelClient) -> tuple[str | None, str | None, str]:  # fmt: skip
    insured = submission.insured.legal_name
    reply = client.structured(
        task=TASK,
        prompt_version=PROMPT_VERSION,
        system=SYSTEM,
        parts=[
            llm.Part.of_text(
                f"Named insured: {insured}\nNumber of things still missing: {len(items)}"
            )
        ],
        schema=SCHEMA,
        max_tokens=800,
    )
    data = reply.data or {}
    return (
        _kept(str(data.get("opening", "")), insured),
        _kept(str(data.get("closing", "")), insured),
        reply.model,
    )


# -- writing and copying ---------------------------------------------------------------------


def write(
    db: Session,
    submission: Submission,
    template: DraftTemplate,
    user: User | None,
    *,
    reason: str | None = None,
    worded_by_model: bool = False,
    client: llm.ModelClient | None = None,
    figure: Decimal | None = None,
) -> Draft:
    """Write a draft from a template, writing the ask items it names. Raises `Refused`
    when there is nothing to ask, or a decline has no reason; `llm.ModelUnavailable` or
    `llm.ModelError` when a model was asked to word it and could not."""
    template = DraftTemplate(template)
    if template not in TEMPLATES:
        raise Refused("That template is not written here")
    if template == DraftTemplate.INDICATION:  # m5e-handoff's: a person's, with the figure
        from app.handoff import indication

        if user is None:
            raise Refused("An indication is drafted by a person")
        return indication.write(db, submission, user, figure)
    # One writer at a time per submission, so two drafts at once ask for nothing twice.
    db.execute(select(Submission.id).where(Submission.id == submission.id).with_for_update())
    # What arrived since without a changed value (a document that repeats what is held)
    # is ticked off first, so a draft never asks for it again.
    ask.tick_off(db, submission)
    items: list[AskItem] = []
    if template == DraftTemplate.DECLINE:
        if not (reason or "").strip():
            raise Refused("A decline draft states the reason you give: give it")
    elif template == DraftTemplate.FOLLOW_UP:
        items = ask.open_items(db, submission)
        if not items:
            raise Refused("Nothing asked for is still open")
    else:
        wanted = _items_for_missing(template, ask.missing(db, submission))
        items = ask.ask(db, submission, wanted)
        if not items:
            raise Refused(f"Nothing is missing for a {TEMPLATE_WORDS[template].lower()} draft")
    opening = closing = None
    model = None
    if worded_by_model:
        if template != DraftTemplate.FOLLOW_UP:
            raise Refused("Only a follow-up may be worded by a model")
        opening, closing, model = _model_wording(submission, items, client or llm.get_client())
    draft = Draft(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        template=template,
        body=body_for(template, submission, items, user, reason, opening, closing),
        items=[str(i.id) for i in items],
        written_by=WrittenBy.MODEL if model and (opening or closing) else WrittenBy.CODE,
        model=model if model and (opening or closing) else None,
        prompt_version=PROMPT_VERSION if model and (opening or closing) else None,
        created_by_user_id=user.id if user else None,
    )
    db.add(draft)
    db.flush()
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="draft.written",
        subject_type="draft",
        subject_id=draft.id,
        submission_id=submission.id,
        summary=f"{TEMPLATE_WORDS[template]} draft written"
        + (f" ({len(items)} items)" if items else "")
        + (", worded by a model" if draft.written_by == WrittenBy.MODEL else ""),
        user=user,
        actor_type=None if user else ActorType.SYSTEM,
        actor_label=None if user else ACTOR,
        details={
            "template": template.value,
            "items": len(items),
            "written_by": str(draft.written_by),
            **({"reason": reason.strip()} if template == DraftTemplate.DECLINE and reason else {}),
        },
    )
    return draft


def copy(db: Session, submission: Submission, draft: Draft, user: User) -> Draft:
    """Mark the draft copied. The person sends it from their own mail; nothing is sent."""
    draft.copied_at = datetime.now(UTC)
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="draft.copied",
        subject_type="draft",
        subject_id=draft.id,
        submission_id=submission.id,
        summary=f"{TEMPLATE_WORDS.get(DraftTemplate(draft.template), 'A')} draft copied",
        user=user,
        details={"template": str(draft.template)},
    )
    return draft


def drafts_of(db: Session, submission: Submission) -> list[Draft]:
    return list(
        db.scalars(
            select(Draft)
            .where(
                Draft.organisation_id == submission.organisation_id,
                Draft.submission_id == submission.id,
                Draft.template.in_([t.value for t in TEMPLATES]),
            )
            .order_by(Draft.created_at.desc())
        )
    )


def draft_of(db: Session, submission: Submission, draft_id: Any) -> Draft | None:
    found: Draft | None = db.scalar(
        select(Draft).where(
            Draft.id == draft_id,
            Draft.organisation_id == submission.organisation_id,
            Draft.submission_id == submission.id,
        )
    )
    return found


# -- the tick ------------------------------------------------------------------------------------


def _follow_up_days(db: Session, organisation: Organisation) -> int:
    settings = db.scalar(
        select(TickSettings).where(TickSettings.organisation_id == organisation.id)
    )
    return settings.follow_up_days if settings else 7


def follow_up_job(db: Session, organisation: Organisation, as_of: date) -> dict[str, int]:
    """Tick job (`JOBS`): for each open submission with asks older than the follow-up days,
    a follow-up draft written by code, and a line in its underwriter's brief. Once per ask:
    a follow-up that already names every overdue item is enough, however "today" moves.
    A draft written on a day with no brief (a weekend) is told on the next day with one.
    Nothing is sent, and no model is asked."""
    days = _follow_up_days(db, organisation)
    overdue = as_of - timedelta(days=days)
    written = told = 0
    for submission in db.scalars(
        select(Submission).where(
            Submission.organisation_id == organisation.id, Submission.stage.in_(OPEN_STAGES)
        )
    ):
        if not ask.open_items(db, submission):
            continue
        ask.tick_off(db, submission)  # what arrived since is not asked for again
        items = [i for i in ask.open_items(db, submission) if i.asked_on and i.asked_on <= overdue]
        if not items:
            continue
        wanted = {str(i.id) for i in items}
        follow_ups = [d for d in drafts_of(db, submission) if d.template == DraftTemplate.FOLLOW_UP]
        if not any(wanted <= set(d.items or []) for d in follow_ups):
            write(db, submission, DraftTemplate.FOLLOW_UP, None)
            written += 1
        # The newest follow-up the tick wrote, not yet copied: told once, in the first
        # brief there is (a weekend has none).
        newest = next(
            (d for d in drafts_of(db, submission) if d.template == DraftTemplate.FOLLOW_UP), None
        )
        if newest is not None and newest.created_by_user_id is None and newest.copied_at is None:
            told += _tell(db, submission, newest, as_of, len(items), days)
    db.flush()
    return {"follow_ups": written, "brief_items": told}


def _tell(db: Session, submission: Submission, draft: Draft, as_of: date, count: int,
          days: int) -> int:  # fmt: skip
    """A line in the day's brief of the underwriter the submission is assigned to, once per
    draft: a brief that already told of it, on any day, is enough."""
    from app.models import Brief

    user_id = submission.assigned_underwriter_id
    if user_id is None:
        return 0
    told = db.scalar(
        select(Brief.id)
        .where(Brief.user_id == user_id, Brief.items.contains([{"draft_id": str(draft.id)}]))
        .limit(1)
    )
    if told is not None:
        return 0
    brief = db.scalar(select(Brief).where(Brief.user_id == user_id, Brief.for_date == as_of))
    if brief is None:
        return 0  # no brief that day (a weekend): the next brief tells it
    brief.items = [
        *(brief.items or []),
        {
            "kind": "follow_up_draft",
            "text": f"A follow-up draft is ready to copy: {count} "
            f"{'thing' if count == 1 else 'things'} asked more than {days} days ago",
            "source": "drafts",
            "draft_id": str(draft.id),
            "submission_id": str(submission.id),
            "reference": submission.reference,
            "insured": submission.insured.legal_name,
        },
    ]
    return 1
