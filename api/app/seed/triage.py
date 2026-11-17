"""Seed step: triage, run on the cleared book by triage's own code (contract section 3).

1. The synthetic profitability table is loaded, labelled synthetic.
2. The first score settings (contract P15) are drafted and submitted by the CUO and
   approved by the head of the profit centre, through the one approval step.
3. Every cleared submission is triaged, as the stage listener would have done it.
4. An underwriter moves the best third of the scored book on to review, so the lanes
   after triage have submissions in review, and declines a few with a reason. Some
   submissions whose decline is suggested stay in "To work" for a person to decide.

Nothing is written by hand: each record comes from the code a person's action runs.
"""

from __future__ import annotations

from sqlalchemy import select
from uw_synth.inputs import PROFITABILITY_TABLE

from app import approval
from app.enums import RoleKey, ScoreState, Stage, VersionOrigin
from app.models import Score, Submission, User
from app.seed.context import SeedContext
from app.triage import profitability
from app.triage import run as triage_run
from app.triage import settings as score_settings
from app.workflow import triage as actions

# How much of the scored book goes on to review, and how many are declined.
TO_REVIEW_SHARE = 3
DECLINED = 3
# Decline-suggested submissions left in "To work" for a person to decide.
KEEP_SUGGESTED = 2


def _holder(context: SeedContext, key: RoleKey) -> User:
    return next(u for u in context.users.values() if key in u.role_keys)


def run(context: SeedContext) -> None:
    db, org = context.db, context.organisation
    owner = _holder(context, RoleKey.CONFIGURATION_OWNER)
    approver = _holder(context, RoleKey.CONFIGURATION_APPROVER)
    underwriter = _holder(context, RoleKey.UNDERWRITER)

    profitability.load(
        db, org.id, PROFITABILITY_TABLE.read_bytes(), PROFITABILITY_TABLE.name, synthetic=True
    )
    version = score_settings.create_draft(db, owner, origin=VersionOrigin.SEED)
    approval.submit(db, owner, version, "The first score settings (contract P15)")
    approval.approve(db, approver, version)
    db.flush()

    cleared = db.scalars(
        select(Submission)
        .where(Submission.organisation_id == org.id, Submission.stage == Stage.CLEARED)
        .order_by(Submission.received_at, Submission.id)
    ).all()
    for submission in cleared:
        triage_run.triage(db, submission, as_of=context.dataset.as_of)
    db.flush()

    triaged = [
        (submission, score)
        for submission, score in db.execute(
            select(Submission, Score)
            .select_from(Submission)
            .join(Score, (Score.submission_id == Submission.id) & Score.is_current.is_(True))
            .where(Submission.organisation_id == org.id, Submission.stage == Stage.TRIAGED)
            .order_by(Submission.reference)
        ).all()
    ]
    scored = sorted(
        (pair for pair in triaged if pair[1].state == ScoreState.SCORED),
        key=lambda pair: (-(pair[1].value or 0), pair[0].reference),
    )
    suggested = [pair for pair in triaged if pair[1].state == ScoreState.DECLINE_SUGGESTED]

    for submission, _ in scored[: len(scored) // TO_REVIEW_SHARE]:
        actions.move_to_review(db, submission, underwriter)
    to_decline = suggested[KEEP_SUGGESTED:][:DECLINED]
    if len(to_decline) < DECLINED:
        lowest = list(reversed(scored[len(scored) // TO_REVIEW_SHARE :]))
        to_decline += lowest[: DECLINED - len(to_decline)]
    for submission, score in to_decline:
        reason = (
            "Every requested line is Undesirable for this class"
            if score.state == ScoreState.DECLINE_SUGGESTED
            else "Weak fit for our appetite and a low likelihood to bind"
        )
        actions.decline(db, submission, underwriter, reason)
    db.flush()
