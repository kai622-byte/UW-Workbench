"""What holds the hand-off at clearance (whole-path 10.3, B2; depth contract DP6): one
check, which the hand-off's workflow file calls as the hand-off's refusal. The hand-off is
refused, saying why, while a possible sanctions match waits on a person (or the names are
not screened yet), and while the clearance has lapsed or been revoked: such a submission
needs clearing again.
"""

from __future__ import annotations

from sqlalchemy.orm import object_session

from app import clock
from app.clearance import sanctions, window
from app.models import Submission, User

SANCTIONS = "A possible sanctions match waits on a person: decide it at clearance first"
NOT_SCREENED = "Not through OFAC screening"
LAPSED = "The clearance has lapsed: it needs clearing again before the hand-off"
REVOKED = "The clearance was revoked: it needs clearing again before the hand-off"


def reason(submission: Submission, *, fresh: bool = False) -> str | None:
    """Why the hand-off is held, or None. `fresh` reads who answers OFAC screening afresh
    (the hand-off under its lock) rather than as this process found it in the last minute."""
    db = object_session(submission)
    if db is None:
        return None
    if submission.stage.value in sanctions.SCREENED_IN and (
        why := sanctions.why_not_screened(db, submission, fresh=fresh)
    ):
        return f"{NOT_SCREENED}: {why}"
    if sanctions.match_open(submission):
        return SANCTIONS
    if window.is_revoked(submission):
        return REVOKED
    if window.is_lapsed(submission, clock.today(db, submission.organisation_id)):
        return LAPSED
    return None


def hand_off_held(submission: Submission) -> bool:
    return reason(submission) is not None


def refuse(submission: Submission, user: User) -> str | None:
    """`Action.refuse` for the hand-off: the hold, before whose submission it is."""
    from app.workflow.ownership import assigned_to_you

    return reason(submission) or assigned_to_you(submission, user)
