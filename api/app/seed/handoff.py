"""Seed step: the hand-off, run on the book in review by this lane's own code (contract
section 3).

1. The CUO loads the endorsement rules file derived from the owner's grid, confirms its
   rules and submits it; the head of the profit centre approves it.
2. Every submission in review gets its recommendations, as the stage listener would.
3. The manager assigns some of them to an underwriter, who hands them off (a file is
   decided on only by its underwriter: depth contract section 11), adjusting one first
   with a reason, and
   records outcomes on a few: quoted (with a premium for one of its lines, as reported),
   bound with the premium as reported, lost, and withdrawn. The second handed off has no
   outcome, ready for a person to draft and record its indication. The rest stay in
   review for a person to work.

Nothing is written by hand: each record comes from the code a person's action runs, after
the same check of what the person may do on that file. The
premiums are synthetic stand-ins for what a rating system would report.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select
from uw_synth.inputs import ENDORSEMENT_RULES

from app import approval, workflow
from app.clearance.holds import hand_off_held
from app.enums import (
    ConfigKind,
    Decision,
    EvaluationTrigger,
    Line,
    OutcomeKind,
    RoleKey,
    Stage,
    VersionOrigin,
)
from app.handoff import endorsements
from app.models import Submission, User
from app.routers.submissions import assign as assign_route
from app.rules import versions
from app.rules.loader import load_rules_file
from app.schemas import AssignRequest
from app.seed.context import SeedContext
from app.workflow import handoff as actions
from app.workflow.core import Action

# The first submissions in review stay there for a person to work (and for the risk
# step's summaries); so do the one waiting on the broker and the one whose loss run holds
# the playbook's planted claim. One of the rest is handed off for each
# outcome below, keeping the last of them in review too.
STAY_IN_REVIEW = 2
# The note on the one handed off with no outcome, which a person indicates.
READY_TO_INDICATE = "Ready for its indication"
# Outcomes recorded on the first handed-off submissions, in this order.
# None: no outcome, the one ready for its indication.
OUTCOMES: tuple[tuple[OutcomeKind, Decimal | None] | None, ...] = (
    (OutcomeKind.QUOTED, Decimal("18450.00")),
    None,
    (OutcomeKind.BOUND, Decimal("42375.50")),
    (OutcomeKind.LOST, None),
    (OutcomeKind.WITHDRAWN, None),
)


def _allowed(submission: Submission, user: User, action: Action) -> None:
    """The check a person's click goes through: the seed may not do what they could not."""
    reason = workflow.ensure_allowed(submission, user, action)
    if reason is not None:
        raise RuntimeError(f"{submission.reference}: {action.name} refused: {reason}")


def _adjust_one(context: SeedContext, submission: Submission, underwriter: User) -> None:
    """Remove the first recommendation on the first line and add another in its place."""
    db = context.db
    chosen = endorsements.selected_set(db, submission)
    if not chosen:
        return
    line, codes = next(iter(chosen.items()))
    catalogue = sorted(
        (e.code for e in endorsements.catalogue_of(db, submission.organisation_id).values()),
        key=endorsements.code_order,
    )
    extra = next((c for c in catalogue if c not in codes), None)
    actions.adjust_endorsements(
        db,
        submission,
        underwriter,
        line=Line(line),
        code=codes[0],
        selected=False,
        reason="Already covered by the insured's current programme",
    )
    if extra is not None:
        actions.adjust_endorsements(
            db,
            submission,
            underwriter,
            line=Line(line),
            code=extra,
            selected=True,
            reason="The broker asked for it in the covering email",
        )


def run(context: SeedContext) -> None:
    db, org = context.db, context.organisation
    owner = context.holder(RoleKey.CONFIGURATION_OWNER)
    approver = context.holder(RoleKey.CONFIGURATION_APPROVER)
    underwriter = context.holder(RoleKey.UNDERWRITER)
    as_of = context.dataset.as_of

    version = load_rules_file(
        db,
        owner,
        ConfigKind.ENDORSEMENT_RULES,
        ENDORSEMENT_RULES.read_bytes(),
        ENDORSEMENT_RULES.name,
        origin=VersionOrigin.SEED,
    )
    versions.decide_all(db, owner, version, Decision.CONFIRMED)
    approval.submit(db, owner, version, "The expected rules from the endorsement grid")
    approval.approve(db, approver, version)
    db.flush()

    in_review = db.scalars(
        select(Submission)
        .where(Submission.organisation_id == org.id, Submission.stage == Stage.IN_REVIEW)
        .order_by(Submission.reference)
    ).all()
    for submission in in_review:
        endorsements.recommend(db, submission, trigger=EvaluationTrigger.REVIEW_STARTED)
    db.flush()

    planted = {s.id for s in context.dataset.submissions if s.planted_claim is not None}
    # The competing broker's pending letter must still be able to take effect. Once
    # handed off, the original submission can no longer be displaced by that letter.
    competing = {
        s.insured_id for s in context.dataset.submissions if s.planted == "competing_broker"
    }
    candidates = [
        s
        for s in in_review[STAY_IN_REVIEW:]
        if s.waiting_on_broker_since is None
        and s.id not in planted
        and s.insured_id not in competing
    ]
    # a sanctions match (or a lapse) holds the hand-off, so the held are passed over
    # before counting, and every outcome below finds a submission.
    handed = [s for s in candidates[:-1] if not hand_off_held(s)][: len(OUTCOMES)]
    manager = context.holder(RoleKey.UNDERWRITING_MANAGER)
    # The first is another underwriter's file, so each underwriter sees one they may not
    # decide on; the rest are the first underwriter's (the one ready for its indication too).
    others = [u for u in context.users.values() if RoleKey.UNDERWRITER in u.role_keys]
    colleague = next((u for u in others if u.id != underwriter.id), underwriter)
    owners: list[User] = []
    for index, submission in enumerate(handed):
        whose = colleague if index == 0 else underwriter
        owners.append(whose)
        # The manager assigns it to its underwriter, as a person would, through the route.
        assign_route(db, manager, submission.id, AssignRequest(underwriter_id=whose.id))
        _allowed(submission, whose, actions.HAND_OFF)
        if index == 0:
            _adjust_one(context, submission, whose)
        note = READY_TO_INDICATE if index < len(OUTCOMES) and OUTCOMES[index] is None else None
        actions.hand_off(db, submission, whose, note)
    db.flush()

    # The outcomes in order: the quote, the one ready for its indication, bound, lost,
    # withdrawn.
    for index, (submission, chosen, whose) in enumerate(
        zip(handed, OUTCOMES, owners, strict=False)
    ):
        if chosen is None:
            continue
        kind, premium = chosen
        # The first quote reports a premium for its first line too, so the file shows a
        # line's premium as reported beside the lines that are unknown.
        by_line = (
            {Line(submission.lines[0]): Decimal("11200.00")}
            if index == 0 and submission.lines
            else None
        )
        _allowed(submission, whose, actions.RECORD_OUTCOME)
        actions.record_outcome(
            db,
            submission,
            whose,
            kind=kind,
            occurred_on=as_of - timedelta(days=1),
            premium=premium,
            line_premiums=by_line,
            note="Synthetic: as the rating system reported it" if premium else None,
            today=as_of,
        )
    db.flush()
