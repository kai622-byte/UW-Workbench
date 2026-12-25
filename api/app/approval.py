"""Two people for a change to the ranking (contract C3, P16, P17).

A version of the appetite rules, the endorsement rules or the score settings applies
only after the CUO submits it and the head of the profit centre approves it. Approving
makes it the current version and supersedes the one before; returning it, with a
comment, makes it a draft again. One `approval` row per round; the person who submitted
can never decide it (the database refuses that too). A model never submits or approves.

This module is the one owner of approval: the score settings and the
endorsement rules call the same three functions.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import activity
from app.enums import AgentKind, ApprovalDecision, ConfigKind, VersionStatus
from app.guide import chat as guide_chat
from app.installation import recovery
from app.models import Approval, BindModel, ConfigVersion, ScoreSettings, SkillFile, User
from app.rules import versions

KIND_WORDS = {
    ConfigKind.APPETITE_RULES: "appetite rules",
    ConfigKind.ENDORSEMENT_RULES: "endorsement rules",
    ConfigKind.SCORE_SETTINGS: "score settings",
    ConfigKind.PLAYBOOK: "playbook",
    ConfigKind.BIND_MODEL: "likelihood model",
    ConfigKind.SKILL_FILES: "skill files",
}


class ApprovalRefused(ValueError):
    """Why a version cannot be submitted, approved or returned now."""

    def __init__(self, reasons: list[str] | str) -> None:
        self.reasons = [reasons] if isinstance(reasons, str) else reasons
        super().__init__("; ".join(self.reasons))


def _score_settings_blockers(db: Session, version: ConfigVersion) -> list[str]:
    """What the version holds, and a finished replay of exactly those numbers (depth
    contract T15), unless no settings are approved yet to replay against."""
    from app.triage.replay import replayed_as_held
    from app.triage.settings import Settings, problems_of

    found = db.scalar(select(ScoreSettings).where(ScoreSettings.version_id == version.id))
    if found is None:
        return ["it has no score settings"]
    settings = Settings.of(version, found)
    problems = problems_of(settings)
    if problems:
        return problems
    approved = db.scalar(
        select(ConfigVersion.id).where(
            ConfigVersion.organisation_id == version.organisation_id,
            ConfigVersion.kind == ConfigKind.SCORE_SETTINGS,
            ConfigVersion.status == VersionStatus.APPROVED,
            ConfigVersion.id != version.id,
        )
    )
    if approved is not None and not replayed_as_held(db, version, settings):
        return [
            "replay it first: no finished replay holds the numbers it holds now, so its effect "
            "on the order has not been seen"
        ]
    return []


def _bind_model_blockers(db: Session, version: ConfigVersion) -> list[str]:
    found = db.scalar(select(BindModel.id).where(BindModel.version_id == version.id))
    return [] if found else ["it has no fitted model"]


def _skill_files_blockers(db: Session, version: ConfigVersion) -> list[str]:
    """A version of the skill files holds skills for both agents, since it replaces the
    one before for both (A7), and every skill its `SKILL.md` (A8). Reads `skill_file`
    rows only."""
    rows = db.execute(
        select(SkillFile.agent, SkillFile.skill, SkillFile.path).where(
            SkillFile.version_id == version.id
        )
    ).all()
    if not rows:
        return ["it holds no skill"]
    skills = {(agent, skill) for agent, skill, _ in rows}
    with_main = {(agent, skill) for agent, skill, path in rows if path == "SKILL.md"}
    held = {agent for agent, _ in skills}
    missing = [
        f"it holds no skill for the {agent} agent" for agent in AgentKind if agent not in held
    ]
    return missing + [
        f"the {agent} skill {skill} has no SKILL.md" for agent, skill in sorted(skills - with_main)
    ]


# What must hold before a version of each kind can be submitted.
READY: dict[ConfigKind, Callable[[Session, ConfigVersion], list[str]]] = {
    # An uploaded guide's draft also waits while the assistant is at work on it.
    ConfigKind.APPETITE_RULES: lambda db, v: versions.blockers(db, v) + guide_chat.blockers(db, v),
    ConfigKind.ENDORSEMENT_RULES: versions.blockers,
    ConfigKind.SCORE_SETTINGS: _score_settings_blockers,
    # A playbook is decided passage by passage, as an appetite guide is (D4).
    ConfigKind.PLAYBOOK: lambda db, v: versions.blockers(db, v) + guide_chat.blockers(db, v),
    ConfigKind.BIND_MODEL: _bind_model_blockers,
    ConfigKind.SKILL_FILES: _skill_files_blockers,
}


def name(version: ConfigVersion) -> str:
    return f"{KIND_WORDS[ConfigKind(version.kind)]} version {version.number}"


def pending(db: Session, version: ConfigVersion) -> Approval | None:
    found: Approval | None = db.scalar(
        select(Approval).where(
            Approval.version_id == version.id, Approval.decision == ApprovalDecision.PENDING
        )
    )
    return found


def _log(
    db: Session, user: User, version: ConfigVersion, action: str, summary: str, comment: str | None
) -> None:
    db.flush()
    activity.record(
        db,
        organisation_id=version.organisation_id,
        action=action,
        subject_type="config_version",
        subject_id=version.id,
        summary=summary,
        user=user,
        details={"kind": str(version.kind), "number": version.number, "comment": comment},
    )


def submit(db: Session, user: User, version: ConfigVersion, note: str | None = None) -> Approval:
    """Send a draft for approval. Refused while anything in it is undecided."""
    db.flush()
    if version.kind == ConfigKind.SCORE_SETTINGS:
        # Asked before the version is locked: a reply that is writing the numbers holds
        # that lock, and Submit is to be refused rather than wait and send them unseen.
        from app.triage import assistant

        busy = assistant.blockers(db, version)
        if busy:
            raise ApprovalRefused(busy)
    db.refresh(version, with_for_update=True)
    if version.status != VersionStatus.DRAFT:
        raise ApprovalRefused(f"Only a draft can be submitted; this one is {version.status}")
    reasons = READY[ConfigKind(version.kind)](db, version)
    if reasons:
        raise ApprovalRefused(reasons)
    last = db.scalar(select(func.max(Approval.round)).where(Approval.version_id == version.id))
    record_change = recovery.writer(db)
    approval = Approval(
        organisation_id=version.organisation_id,
        version_id=version.id,
        round=(last or 0) + 1,
        submitted_by_user_id=user.id,
        submitted_at=datetime.now(UTC),
        submitter_note=(note or "").strip() or None,
        decision=ApprovalDecision.PENDING,
    )
    db.add(approval)
    version.status = VersionStatus.SUBMITTED
    _log(
        db,
        user,
        version,
        "config.submitted",
        f"Submitted {name(version)} for approval",
        approval.submitter_note,
    )
    record_change({"kind": "policy", "target": str(approval.id)})
    return approval


def _decidable(
    db: Session, user: User, version: ConfigVersion, expected_round: int | None
) -> Approval:
    # Submit takes the same lock. A return and resubmission can leave the status
    # unchanged while replacing the round that was on the person's screen.
    db.refresh(version, with_for_update=True)
    approval = pending(db, version)
    if approval is not None and approval.submitted_by_user_id == user.id:
        raise ApprovalRefused("You submitted this version, so someone else must decide it")
    if (
        version.status != VersionStatus.SUBMITTED
        or approval is None
        or expected_round != approval.round
    ):
        raise ApprovalRefused("Reload the version and check the current round before deciding")
    return approval


def approve(
    db: Session,
    user: User,
    version: ConfigVersion,
    comment: str | None = None,
    *,
    expected_round: int | None = None,
) -> Approval:
    """Approve a submitted version: it becomes current and the one before is superseded.
    A score settings version is held to what submitting it is (one of the earlier structure
    submitted before that structure was refused is returned, not approved)."""
    approval = _decidable(db, user, version, expected_round)
    if version.kind == ConfigKind.SCORE_SETTINGS:
        reasons = READY[ConfigKind.SCORE_SETTINGS](db, version)
        if reasons:
            raise ApprovalRefused(reasons)
    record_change = recovery.writer(db)
    now = datetime.now(UTC)
    approval.decision = ApprovalDecision.APPROVED
    approval.decided_by_user_id = user.id
    approval.decided_at = now
    approval.comment = (comment or "").strip() or None
    current = db.scalar(
        select(ConfigVersion).where(
            ConfigVersion.organisation_id == version.organisation_id,
            ConfigVersion.kind == version.kind,
            ConfigVersion.status == VersionStatus.APPROVED,
        )
    )
    if current is not None:
        current.status = VersionStatus.SUPERSEDED
        db.flush()  # one approved version per kind, so the old one steps down first
    version.status = VersionStatus.APPROVED
    version.approved_at = now
    _log(
        db,
        user,
        version,
        "config.approved",
        f"Approved {name(version)}; it is now current",
        approval.comment,
    )
    record_change({"kind": "policy", "target": str(approval.id)})
    return approval


def return_version(
    db: Session,
    user: User,
    version: ConfigVersion,
    comment: str | None,
    *,
    expected_round: int | None,
) -> Approval:
    """Return a submitted version with a comment: it is a draft again."""
    approval = _decidable(db, user, version, expected_round)
    text = (comment or "").strip()
    if not text:
        raise ApprovalRefused("Say why it is returned")
    record_change = recovery.writer(db)
    approval.decision = ApprovalDecision.RETURNED
    approval.decided_by_user_id = user.id
    approval.decided_at = datetime.now(UTC)
    approval.comment = text
    version.status = VersionStatus.DRAFT
    _log(db, user, version, "config.returned", f"Returned {name(version)}: {text}", text)
    record_change({"kind": "policy", "target": str(approval.id)})
    return approval


def waiting(db: Session, organisation_id: object) -> list[ConfigVersion]:
    """The versions waiting for approval, oldest submission first."""
    return list(
        db.scalars(
            select(ConfigVersion)
            .join(Approval, Approval.version_id == ConfigVersion.id)
            .where(
                ConfigVersion.organisation_id == organisation_id,
                ConfigVersion.status == VersionStatus.SUBMITTED,
                Approval.decision == ApprovalDecision.PENDING,
            )
            .order_by(Approval.submitted_at)
        )
    )
