"""Seed step: the workbench's own skill files for the two underwriter agents (depth
contract section 17, A7 to A9), loaded from `synth/uw_synth/inputs/skills/` as a draft
through the loader, submitted by the configuration owner and approved by the approver
through `app.approval`, as two people would.

It runs no agent and writes no run, definition, settings row or finding: with no model
key there is nothing to run, and a run exists only where a person started one.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session
from uw_synth.inputs import HERE

from app import approval
from app.agent import skills
from app.enums import ConfigKind, RoleKey
from app.models import ConfigVersion, Organisation, Role, User, UserRole
from app.seed.context import SeedContext

SKILLS = HERE / "skills"


def _approve_repository_files(db: Session, owner: User, approver: User) -> ConfigVersion:
    version = skills.load_folder(db, owner, SKILLS)
    submitted = approval.submit(db, owner, version, "The workbench's own skill files, as written")
    approval.approve(db, approver, version, expected_round=submitted.round)
    db.flush()
    return version


def run(context: SeedContext) -> None:
    owner = context.holder(RoleKey.CONFIGURATION_OWNER)
    approver = context.holder(RoleKey.CONFIGURATION_APPROVER)
    _approve_repository_files(context.db, owner, approver)


def _holder(db: Session, organisation: Organisation, key: RoleKey) -> User | None:
    found: User | None = db.scalar(
        select(User)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(User.organisation_id == organisation.id, Role.key == key)
        .order_by(User.email)
        .limit(1)
    )
    return found


def add_if_missing(db: Session) -> list[str]:
    """On a database seeded before this step was added (a review link keeps its database),
    load and approve the repository's skill files for each organisation that has no
    version of them at all, as the seed would have. One that has any, a draft included,
    is left as it is. Returns the organisations' names it loaded them for."""
    added: list[str] = []
    for organisation in db.scalars(select(Organisation).order_by(Organisation.name)):
        held = db.scalar(
            select(ConfigVersion.id).where(
                ConfigVersion.organisation_id == organisation.id,
                ConfigVersion.kind == ConfigKind.SKILL_FILES,
            )
        )
        owner = _holder(db, organisation, RoleKey.CONFIGURATION_OWNER)
        approver = _holder(db, organisation, RoleKey.CONFIGURATION_APPROVER)
        if held is None and owner is not None and approver is not None:
            _approve_repository_files(db, owner, approver)
            added.append(organisation.name)
    return added
