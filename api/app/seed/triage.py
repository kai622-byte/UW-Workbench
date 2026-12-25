"""Seed step: triage, run on the cleared book by triage's own code (contract section 3).

1. The synthetic profitability table is loaded, labelled synthetic.
2. The first score settings of structure 2 (depth contract 20.2) are drafted and
   submitted by the CUO and approved by the head of the profit centre, through the one
   approval step.
3. The underwriting manager writes two assignment rules (DP7): commercial auto to a team
   taken in turn, and one industry segment to one underwriter. The rest stays
   unassigned, for a manager to assign or an underwriter to claim.
4. Every cleared submission is triaged, as the stage listener would have done it, and
   is assigned by the first rule that matches.
5. An underwriter moves the first third of the scored book, rounded up, in the queue's
   order, on to review, so the lanes after triage have submissions in review, and declines
   a few with a reason. Some submissions whose decline is suggested stay in "To work" for a
   person to decide.
6. An underwriter drops one line of a submission with three or more lines (DP10).
7. The CUO loads the synthetic placeholder likelihood model as a draft, replays it over
   the closed history to see how the ranking would differ, and discards the draft: one
   replay to read, and no model waiting, so a person can load one.

Nothing is written by hand: each record comes from the code a person's action runs.
"""

from __future__ import annotations

import math

from sqlalchemy import select
from uw_synth.inputs import LIKELIHOOD_MODEL, PROFITABILITY_TABLE

from app import approval
from app.enums import ConfigKind, Line, ReplayScope, RoleKey, ScoreState, Stage, VersionOrigin
from app.models import IndustryType, Score, Submission, User
from app.queue.shapes import underwriters
from app.rules import versions
from app.rules.industry import current_appetite_version
from app.seed.context import SeedContext
from app.triage import assignment, bind_model, profitability, replay, tiers
from app.triage import run as triage_run
from app.triage import settings as score_settings
from app.workflow import triage as actions

# How much of the scored book goes on to review (a third, rounded up), and how many are
# declined.
TO_REVIEW_SHARE = 3
DECLINED = 3
# Decline-suggested submissions left in "To work" for a person to decide.
KEEP_SUGGESTED = 4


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
    submitted = approval.submit(
        db, owner, version, "The first score settings (depth contract 20.2)"
    )
    approval.approve(db, approver, version, expected_round=submitted.round)
    db.flush()

    manager = _holder(context, RoleKey.UNDERWRITING_MANAGER)
    people = underwriters(db, org.id)
    priya, team = people[0], people[1:3]
    for found in people:
        if found.name.startswith("Priya"):
            priya = found
            team = [u for u in people if u.id != found.id][:2]
    appetite = current_appetite_version(db, org.id)
    segment = db.scalar(
        select(IndustryType.segment)
        .where(IndustryType.organisation_id == org.id, IndustryType.version_id == appetite.id)
        .order_by(IndustryType.segment)
        .limit(1)
    ) if appetite else None  # fmt: skip
    assignment.replace(
        db,
        manager,
        [
            assignment.RuleIn(line=Line.COMMERCIAL_AUTO, team=[u.id for u in team]),
            assignment.RuleIn(industry_segment=segment, assign_to_user_id=priya.id),
        ],
    )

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
    order = [t.value for t in tiers.ORDER]
    # The queue's order (depth contract T21): the tier, then the score.
    scored = sorted(
        (pair for pair in triaged if pair[1].state == ScoreState.SCORED),
        key=lambda pair: (order.index(pair[1].tier), -(pair[1].value or 0), pair[0].reference),
    )
    suggested = [pair for pair in triaged if pair[1].state == ScoreState.DECLINE_SUGGESTED]

    to_review = math.ceil(len(scored) / TO_REVIEW_SHARE)
    for submission, _ in scored[:to_review]:
        actions.move_to_review(db, submission, underwriter)
    to_decline = suggested[KEEP_SUGGESTED:][:DECLINED]
    if len(to_decline) < DECLINED:
        lowest = list(reversed(scored[to_review:]))
        to_decline += lowest[: DECLINED - len(to_decline)]
    for submission, score in to_decline:
        reason = (
            "Every requested line that is not N/A is Undesirable for this class"
            if score.state == ScoreState.DECLINE_SUGGESTED
            else "Weak fit for our appetite and a low likelihood to bind"
        )
        actions.decline(db, submission, underwriter, reason)
    db.flush()

    remaining = list(
        db.scalars(
            select(Submission)
            .where(Submission.organisation_id == org.id, Submission.stage == Stage.TRIAGED)
            .order_by(Submission.reference)
        )
    )
    several = [s for s in remaining if len(s.lines) >= 3] or [
        s for s in remaining if len(s.lines) >= 2
    ]
    if several:
        # One the first underwriter does not hold, so others can see "Restore" offered.
        chosen = next(
            (s for s in several if s.assigned_underwriter_id != underwriter.id), several[0]
        )
        line = chosen.lines[-1]
        dropper = next((u for u in people if u.id == chosen.assigned_underwriter_id), underwriter)
        actions.drop_line(db, chosen, dropper, line, "The broker has placed this line elsewhere")
    db.flush()

    model = bind_model.load(
        db,
        owner,
        LIKELIHOOD_MODEL.read_bytes(),
        LIKELIHOOD_MODEL.name,
        origin=VersionOrigin.SEED,
    )
    run = replay.start(
        db, owner, org.id, {ConfigKind.BIND_MODEL.value: str(model.id)}, ReplayScope.CLOSED_HISTORY
    )
    replay.execute(db, run)
    versions.discard(db, owner, model)
    db.flush()
