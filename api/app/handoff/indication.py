"""The indication draft (depth contract DP2, way B): text to copy, written by code around
the figure the underwriter typed from the rating system, the submission's lines and its
insured. The workbench puts no figure of its own into it, and nothing is sent: the
person copies it into their own mail, then records "Indicated" with its date.

Registered in the drafts panel (`app.risk.drafts`), which lists it, marks it copied and
calls `write` for it.
"""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy.orm import Session

from app import activity
from app.clearance.renewal import LINE_WORDS
from app.enums import DraftTemplate, OutcomeKind, Stage, WrittenBy
from app.handoff.outcomes import Refused as OutcomeRefused
from app.handoff.outcomes import check_premium
from app.models import Draft, Submission, User

WORDS = "Indication"


def offered(db: Session, submission: Submission, user: User | None = None) -> bool:
    """An indication follows the hand-off and comes before the quote (DP2): offered while
    the submission is ready for rating with neither an indication nor a quote recorded.
    Once one is recorded, the draft then record is done."""
    from app.handoff.outcomes import of
    from app.workflow.ownership import after_hand_off

    if submission.stage != Stage.READY_FOR_RATING:
        return False
    if user is not None and after_hand_off(submission, user) is not None:
        return False  # not their file: the indication is its underwriter's to draft
    done = (OutcomeKind.QUOTED, OutcomeKind.INDICATED)
    return not any(o.kind in done for o in of(db, submission))


def _lines(submission: Submission) -> str:
    dropped = submission.dropped
    words = [
        LINE_WORDS.get(line, line).lower() for line in submission.lines or [] if line not in dropped
    ]
    if not words:
        return ""
    if len(words) == 1:
        return words[0]
    return ", ".join(words[:-1]) + " and " + words[-1]


def figure_words(figure: Decimal) -> str:
    """The figure as typed, with its thousands marked: never rounded or changed."""
    return f"{figure:,f}"


def body(submission: Submission, figure: Decimal, user: User | None) -> str:
    from app.risk.drafts import _effective, _greeting, _sign

    insured = submission.insured.legal_name
    lines = _lines(submission)
    return "\n\n".join(
        [
            f"Subject: Indication for {insured} ({submission.reference})",
            _greeting(submission),
            f"Thank you for the submission for {insured}{_effective(submission)}."
            + (
                f" For {lines}, our indication is {figure_words(figure)}."
                if lines
                else f" Our indication is {figure_words(figure)}."
            ),
            "This is an indication, not a quote.",
            _sign(user),
        ]
    )


def write(db: Session, submission: Submission, user: User, figure: Decimal | None) -> Draft:
    """The indication draft around `figure`, as the person typed it. Raises
    `app.risk.drafts.Refused` when it cannot be written."""
    from app.risk.drafts import Refused
    from app.workflow.ownership import after_hand_off

    if (reason := after_hand_off(submission, user)) is not None:
        raise Refused(reason)
    if not offered(db, submission):
        raise Refused(
            "An indication is drafted once the submission is ready for rating, and only until "
            "an indication or a quote is recorded"
        )
    try:
        value = check_premium(figure)
    except OutcomeRefused as exc:
        raise Refused(str(exc)) from None
    if value is None:
        raise Refused("Type the figure you got from the rating system")
    draft = Draft(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        template=DraftTemplate.INDICATION,
        body=body(submission, value, user),
        items=[],
        written_by=WrittenBy.CODE,
        created_by_user_id=user.id,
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
        summary=f"{WORDS} draft written",
        user=user,
        # The figure stays in the draft's text alone (design decision 6).
        details={"template": DraftTemplate.INDICATION.value, "items": 0, "written_by": "code"},
    )
    return draft
