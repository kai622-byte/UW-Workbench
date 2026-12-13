"""Who may do what: clearance, its flags and the renewal mark; broker of record letters,
escalating and revoking a clearance, sanctions matches and the clearance settings."""

from datetime import date, timedelta

from app.auth.permissions import Permission as P
from app.clearance import engine
from app.enums import RoleKey as R
from app.enums import Stage
from app.models import Submission, User
from app.workflow import clearance as clearance_actions
from sqlalchemy import func, select
from sqlalchemy.orm import Session

# Everyone who reads submissions: every role but the technical lead (depth contract 2).
EVERYONE = set(R) - {R.TECHNICAL_LEAD}
WORKERS = {R.UNDERWRITER, R.UNDERWRITING_ASSISTANT, R.UNDERWRITING_MANAGER}
READ = P.SUBMISSION_READ
# Only the configuration owner and the configuration approver revoke (whole-path B2).
REVOKERS = {R.CONFIGURATION_OWNER, R.CONFIGURATION_APPROVER}
CONFIG_READERS = {
    R.UNDERWRITING_MANAGER, R.PRICING_ACTUARY, R.CONFIGURATION_OWNER, R.CONFIGURATION_APPROVER
}  # fmt: skip
LETTER = "/api/submissions/{submission_id}/clearance/letters"

# method, path, permission (or "public", "signed in"), roles, (action, needs a person)
ROWS = [
    ("GET", "/api/clearance", READ, EVERYONE),
    ("GET", "/api/submissions/{submission_id}/clearance", READ, EVERYONE),
    ("GET", "/api/submissions/{submission_id}/renewal", READ, EVERYONE),
    (
        "POST",
        "/api/submissions/{submission_id}/clearance/{finding_id}/resolve",
        P.CLEARANCE_RESOLVE,
        WORKERS,
        ("resolve_clearance", True),
    ),
    (
        "POST",
        "/api/submissions/{submission_id}/clearance/clear-without-minimum",
        P.CLEARANCE_RESOLVE,
        WORKERS,
        ("clear_without_minimum", True),
    ),
    (
        "PUT",
        "/api/submissions/{submission_id}/renewal",
        P.CLEARANCE_RESOLVE,
        WORKERS,
        ("set_renewal", True),
    ),
    ("GET", "/api/clearance/settings", P.CONFIG_READ, CONFIG_READERS),
    ("PUT", "/api/clearance/settings", P.CONFIG_EDIT, {R.CONFIGURATION_OWNER}),
    ("POST", LETTER, P.CLEARANCE_RESOLVE, WORKERS, ("record_letter", True)),
    ("POST", LETTER + "/{letter_id}/reject", P.CLEARANCE_RESOLVE, WORKERS, ("reject_letter", True)),
    (
        "POST",
        LETTER + "/{letter_id}/rescind",
        P.CLEARANCE_RESOLVE,
        WORKERS,
        ("record_rescission", True),
    ),
    (
        "POST",
        "/api/submissions/{submission_id}/clearance/escalate",
        P.CLEARANCE_RESOLVE,
        WORKERS,
        ("escalate_clearance", True),
    ),
    (
        "POST",
        "/api/submissions/{submission_id}/clearance/revoke",
        P.CLEARANCE_REVOKE,
        REVOKERS,
        ("revoke_clearance", True),
    ),
    (
        "POST",
        "/api/submissions/{submission_id}/clearance/restore",
        P.CLEARANCE_REVOKE,
        REVOKERS,
        ("restore_clearance", True),
    ),
    (
        "POST",
        "/api/submissions/{submission_id}/clearance/sanctions/{finding_id}/resolve",
        P.CLEARANCE_RESOLVE,
        WORKERS,
        ("resolve_sanctions_match", True),
    ),
]


def PREPARE(db: Session) -> None:
    """The seeded book has no submission that lacks the minimum to be cleared: take one
    unassigned cleared (or, once triage's seed step ran, triaged) submission back to
    extracted with no effective date, and run clearance on it, so
    `clear_without_minimum` is offered."""
    submission = db.scalars(
        select(Submission)
        .where(
            Submission.stage.in_((Stage.CLEARED, Stage.TRIAGED)),
            Submission.assigned_underwriter_id.is_(None),
            Submission.reference.startswith("SUB-"),
            # The seed's one dropped line stays triaged, so `restore_line` is offered.
            func.jsonb_array_length(Submission.dropped_lines) == 0,
        )
        .order_by(Submission.reference)
        .limit(1)
    ).one()
    submission.stage = Stage.EXTRACTED
    submission.effective_date = None
    db.flush()
    engine.run(db, submission)
    assert not engine.qualifies(submission)
    # And one clearance escalated, so `revoke_clearance` is offered.
    held, revoked = db.scalars(
        select(Submission)
        .where(
            Submission.stage.in_((Stage.CLEARED, Stage.TRIAGED)),
            Submission.cleared_until.is_not(None),
            Submission.clearance_escalated_at.is_(None),
            Submission.assigned_underwriter_id.is_(None),
            Submission.reference.startswith("SUB-"),
        )
        .order_by(Submission.reference)
        .limit(2)
    ).all()
    # Holding whatever the real date is when the tests run.
    held.cleared_until = date.today() + timedelta(days=3650)
    priya = db.scalars(select(User).where(User.email.startswith("priya"))).one()
    clearance_actions.escalate_clearance(db, held, "Replies with nothing in them", priya)
    revoker = db.scalars(select(User).where(User.email.startswith("silas"))).one()
    revoked.cleared_until = held.cleared_until
    clearance_actions.escalate_clearance(db, revoked, "No documents", priya)
    clearance_actions.revoke_clearance(db, revoked, "The replies supplied no documents", revoker)
