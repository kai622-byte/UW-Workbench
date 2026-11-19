"""Who may do what: clearance, its flags and the renewal mark."""

from app.auth.permissions import Permission as P
from app.clearance import engine
from app.enums import RoleKey as R
from app.enums import Stage
from app.models import Submission
from sqlalchemy import select
from sqlalchemy.orm import Session

# Everyone who reads submissions: every role but the technical lead (depth contract 2).
EVERYONE = set(R) - {R.TECHNICAL_LEAD}
WORKERS = {R.UNDERWRITER, R.UNDERWRITING_ASSISTANT, R.UNDERWRITING_MANAGER}
READ = P.SUBMISSION_READ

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
        )
        .order_by(Submission.reference)
        .limit(1)
    ).one()
    submission.stage = Stage.EXTRACTED
    submission.effective_date = None
    db.flush()
    engine.run(db, submission)
    assert not engine.qualifies(submission)
