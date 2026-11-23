"""Seed step: the workbench's own skill files for the two underwriter agents (depth
contract section 17, A7 to A9), loaded from `synth/uw_synth/inputs/skills/` as a draft
through the loader, submitted by the configuration owner and approved by the approver
through `app.approval`, as two people would.

It runs no agent and writes no run, definition, settings row or finding: with no model
key there is nothing to run, and a run exists only where a person started one.
"""

from __future__ import annotations

from uw_synth.inputs import HERE

from app import approval
from app.agent import skills
from app.enums import RoleKey
from app.seed.context import SeedContext

SKILLS = HERE / "skills"


def run(context: SeedContext) -> None:
    db = context.db
    owner = context.holder(RoleKey.CONFIGURATION_OWNER)
    approver = context.holder(RoleKey.CONFIGURATION_APPROVER)
    version = skills.load_folder(db, owner, SKILLS)
    approval.submit(db, owner, version, "The workbench's own skill files, as written")
    approval.approve(db, approver, version)
    db.flush()
