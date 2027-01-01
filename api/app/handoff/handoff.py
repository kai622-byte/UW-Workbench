"""The hand-off ready for rating (design decision 2): a logged decision by a person.

A person moves a submission in review to ready for rating, with its endorsement set as
it stands. The workbench prepares no rating inputs, so nothing about them blocks the
hand-off. The values the endorsement selection and the hand-off rested on are recorded
(`decision_basis`), so a later change raises an attention item naming them.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app import activity, decisions
from app.clearance import holds
from app.enums import ConfigKind, DecisionKind, EvaluationKind, Stage
from app.handoff import endorsements, settled
from app.models import Submission, User
from app.rules.evaluate import current_evaluation
from app.rules.loader import current_version
from app.workflow import moves


def hand_off(db: Session, submission: Submission, user: User, note: str | None = None) -> None:
    """Hand `submission` off as ready for rating, as `user`, with an optional note."""
    text = (note or "").strip() or None
    endorsements.lock(db, submission)
    if submission.stage != Stage.IN_REVIEW:
        raise endorsements.Refused("Only a submission in review is handed off")
    # A name or a match may have come since the hand-off was offered: read the hold again.
    if held := holds.reason(submission, user, fresh=True):
        raise endorsements.Refused(held)
    evaluation = current_evaluation(db, submission, EvaluationKind.ENDORSEMENT_RULES)
    org = submission.organisation_id
    if evaluation is None and current_version(db, org, ConfigKind.ENDORSEMENT_RULES):
        # The recommendations follow the move to review in the background: hand off only
        # once a person can have seen them.
        raise endorsements.Refused(
            "The endorsement recommendations have not run yet; look at them, then hand off"
        )
    chosen = endorsements.selected_set(db, submission)
    read = endorsements.reads(db, submission, evaluation)
    # The endorsement selection's basis stays as its recommendations recorded it: they
    # were worked out on those values, whatever has changed since (contract P19).
    decisions.record_basis(db, submission, DecisionKind.HAND_OFF, read, user)
    count = sum(len(codes) for codes in chosen.values())
    warned = settled.entry(settled.warnings(db, submission, user))
    names = "; ".join(line["text"] for line in warned)
    warning = f"{len(warned)} warning{'s' if len(warned) != 1 else ''} settled: {names}"
    stop = "" if text and text[-1] in ".!?" else "."
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="handoff.handed_off",
        subject_type="submission",
        subject_id=submission.id,
        submission_id=submission.id,
        summary=(
            f"Handed off ready for rating with {count} endorsement{'s' if count != 1 else ''}"
            + (f": {text}" if text else "")
            + (f"{stop} {warning}" if warned else "")
        ),
        user=user,
        details={
            "endorsements": chosen,
            "evaluation_id": str(evaluation.id) if evaluation else None,
            **({"note": text} if text else {}),
            **({"settled": warned} if warned else {}),
        },
    )
    moves.move_stage(db, submission, Stage.READY_FOR_RATING, user=user, reason=text)
    db.flush()
