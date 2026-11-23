"""Outside data on a submission: ask a source, read its latest answer, hide a finding.

The sources themselves are registered in `app.outside`; this module stores nothing a
source did not return and changes no finding except to hide or show it, with a reason.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity
from app.enums import OutsideSource
from app.models import OutsideDataResult, OutsideFinding, Submission, User
from app.outside import sources


class Refused(ValueError):
    """Why the change cannot be made, in words for the person."""


WEB_REFUSAL = "The web is searched by the underwriter agent; it cannot be asked for here"


def request(
    db: Session, submission: Submission, user: User | None, source: OutsideSource
) -> OutsideDataResult:
    """Ask `source` about the submission's insured and store its answer."""
    if source == OutsideSource.WEB:
        # Written only by an underwriter agent's run (depth contract A14): no connector.
        raise Refused(WEB_REFUSAL)
    found = sources().get(source)
    if found is None:
        raise Refused("That source is not connected")
    result = found.fetch(db, submission, user)
    count = len(results_findings(db, result))
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="outside_data.requested",
        subject_type="outside_data_result",
        subject_id=result.id,
        submission_id=submission.id,
        summary=(
            f"Asked {found.name} ({'synthetic' if found.synthetic else 'live'}):"
            f" {result.status.replace('_', ' ')}, {count} finding{'s' if count != 1 else ''}"
        ),
        user=user,
        details={"source": str(source), "status": str(result.status), "findings": count},
    )
    return result


def latest(db: Session, submission: Submission, source: OutsideSource) -> OutsideDataResult | None:
    found: OutsideDataResult | None = db.scalar(
        select(OutsideDataResult)
        .where(
            OutsideDataResult.organisation_id == submission.organisation_id,
            OutsideDataResult.submission_id == submission.id,
            OutsideDataResult.source == source,
        )
        .order_by(OutsideDataResult.requested_at.desc(), OutsideDataResult.id.desc())
        .limit(1)
    )
    return found


def fetch_count(db: Session, submission: Submission, source: OutsideSource) -> int:
    return len(
        db.scalars(
            select(OutsideDataResult.id).where(
                OutsideDataResult.organisation_id == submission.organisation_id,
                OutsideDataResult.submission_id == submission.id,
                OutsideDataResult.source == source,
            )
        ).all()
    )


def results_findings(db: Session, result: OutsideDataResult) -> list[OutsideFinding]:
    return list(
        db.scalars(
            select(OutsideFinding)
            .where(
                OutsideFinding.organisation_id == result.organisation_id,
                OutsideFinding.result_id == result.id,
            )
            .order_by(OutsideFinding.occurred_on.desc().nulls_last(), OutsideFinding.id)
        )
    )


def finding_of(db: Session, submission: Submission, finding_id: object) -> OutsideFinding | None:
    found: OutsideFinding | None = db.scalar(
        select(OutsideFinding)
        .join(OutsideDataResult, OutsideDataResult.id == OutsideFinding.result_id)
        .where(
            OutsideFinding.id == finding_id,
            OutsideFinding.organisation_id == submission.organisation_id,
            OutsideDataResult.organisation_id == submission.organisation_id,
            OutsideDataResult.submission_id == submission.id,
        )
    )
    return found


def set_hidden(
    db: Session, submission: Submission, finding: OutsideFinding, user: User, hidden: bool,
    reason: str | None,
) -> None:  # fmt: skip
    """Hide a finding that is not about this insured, or show it again, with a reason.
    A hidden finding stays stored."""
    text = (reason or "").strip()
    if not text:
        raise Refused("A reason is required")
    if finding.hidden == hidden:
        raise Refused("The finding is already hidden" if hidden else "The finding is shown")
    finding.hidden = hidden
    finding.hidden_reason = text if hidden else None
    finding.hidden_by_user_id = user.id if hidden else None
    activity.record(
        db,
        organisation_id=submission.organisation_id,
        action="outside_finding.hidden" if hidden else "outside_finding.shown",
        subject_type="outside_finding",
        subject_id=finding.id,
        submission_id=submission.id,
        summary=(
            f"Hid a finding ({finding.source_reference or 'no reference'}): {text}"
            if hidden
            else f"Showed a finding again ({finding.source_reference or 'no reference'}): {text}"
        ),
        user=user,
        details={"reason": text, "hidden": hidden},
    )
