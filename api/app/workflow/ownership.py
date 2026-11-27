"""Whose submission it is (contract section 3).

- **Assign to me** is open only to the underwriter who brought the submission in: the
  person who uploaded the email that started it, who forwarded it to the central
  mailbox, or to whom the broker addressed it. A copy (cc) does not count, and nor do
  later emails on the submission. Anyone else is assigned by a person who can assign,
  or by the assignment rules.
- **Deciding** (moving on, declining, withdrawing, dropping a line, the endorsements and
  the hand-off) is open only to the underwriter it is assigned to, or to a person who
  can assign it.
- **The expiring premium** (depth contract T10): giving or correcting a line's expiring
  premium, from extracted to in review, is open only to the underwriter it is assigned
  to, or to a person who can assign it.
- **After the hand-off**: recording an outcome and drafting
  the indication follow the same rule for a person whose role decides hand-offs. A role
  that records outcomes without deciding hand-offs (one that supports the underwriters)
  records them on any file, as before.

Both are refusals on an action (`Action.refuse`), so the screen and the endpoint read
the same answer from `allowed_actions`. The words name no role (AGENTS.md, API).
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, object_session

from app.auth.permissions import Permission, has_permission
from app.enums import EmailLinkRole, Stage
from app.models import EmailSubmission, InboundEmail, Submission, User

NOT_ASSIGNED = "Assigned to someone else: only they, or a person who can assign it, may do this"
UNASSIGNED = "Not assigned yet: it must be assigned to you first"
ALREADY_YOURS = "Already assigned to you"
NOT_BROUGHT_IN = (
    "You did not upload or forward the email that started this submission, and it was"
    " not addressed to you: a person who can assign it may assign it to you"
)
NO_ORIGIN = (
    "No email started this submission in the workbench: a person who can assign it may"
    " assign it to you"
)


def origin_email(db: Session, submission: Submission) -> InboundEmail | None:
    """The email that started the submission, if it came in through intake."""
    return db.scalar(
        select(InboundEmail)
        .join(EmailSubmission, EmailSubmission.inbound_email_id == InboundEmail.id)
        .where(
            EmailSubmission.organisation_id == submission.organisation_id,
            EmailSubmission.submission_id == submission.id,
            EmailSubmission.role == EmailLinkRole.ORIGIN,
        )
        .order_by(InboundEmail.received_at)
        .limit(1)
    )


def brought_in_by(email: InboundEmail, user: User) -> bool:
    """Whether this person uploaded, forwarded or was sent the email."""
    if email.uploaded_by_user_id == user.id:
        return True
    mine = user.email.strip().lower()
    return mine in {
        (email.forwarded_by or "").strip().lower(),
        (email.recipient or "").strip().lower(),
    }


def may_claim(submission: Submission, user: User) -> str | None:
    """Why this person may not assign the submission to themselves, or None."""
    if submission.assigned_underwriter_id == user.id:
        return ALREADY_YOURS
    db = object_session(submission)
    email = origin_email(db, submission) if db is not None else None
    if email is None:
        return NO_ORIGIN
    return None if brought_in_by(email, user) else NOT_BROUGHT_IN


def assigned_to_you(submission: Submission, user: User) -> str | None:
    """Why this person may not decide on the submission, or None."""
    if submission.assigned_underwriter_id == user.id:
        return None
    if has_permission(user.role_keys, Permission.SUBMISSION_ASSIGN):
        return None
    if submission.assigned_underwriter_id is None:
        return UNASSIGNED
    return NOT_ASSIGNED


def after_hand_off(submission: Submission, user: User) -> str | None:
    """Why this person may not record an outcome or draft the indication, or None. A
    person whose role decides hand-offs needs the submission to be theirs (or to be able
    to assign it); a supporting role that records outcomes does not."""
    if not has_permission(user.role_keys, Permission.HANDOFF_DECIDE):
        return None
    return assigned_to_you(submission, user)


# Where a line's expiring premium may be given or corrected (T10).
PREMIUM_STAGES = (Stage.EXTRACTED, Stage.CLEARED, Stage.TRIAGED, Stage.IN_REVIEW)
PREMIUM_NOT_NOW = "A line's expiring premium is given from extracted to in review"


def gives_expiring_premium(path: str) -> bool:
    """Whether a path (`coverage.<line>.expiring_premium`, however it is spaced) or a
    fact's field (`requested_coverage.<line>.expiring_premium`, with or without its record
    before it) is a line's expiring premium: read as the field schema reads it, so no
    spelling escapes the refusal."""
    from app.extraction import fields

    text = path.strip().removeprefix("submission.")
    if text.startswith("requested_coverage."):
        text = "coverage." + text.removeprefix("requested_coverage.")
    parsed = fields.parse_path(text)
    return (
        parsed is not None
        and parsed.group in fields.COVERAGE_GROUPS
        and parsed.spec.name == "expiring_premium"
    )


PREMIUM_NOT_YOURS = "Only a person who confirms or corrects values gives an expiring premium"


def may_give_expiring_premium(submission: Submission, user: User) -> str | None:
    """Why this person may not give or correct a line's expiring premium, or None: the one
    test for offering the entry and for taking it."""
    if not has_permission(user.role_keys, Permission.FACT_REVIEW):
        return PREMIUM_NOT_YOURS
    if submission.stage not in PREMIUM_STAGES:
        return PREMIUM_NOT_NOW
    return assigned_to_you(submission, user)
