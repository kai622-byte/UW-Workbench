"""Seed step: the expected appetite rules, loaded, confirmed, submitted and approved
through this lane's own functions, as two people would (contract section 8).

The CUO loads the rules file derived from the owner's grid, confirms its rules, and
submits it; the head of the profit centre approves it, which makes it current. No rule
is written by hand here, and nothing is evaluated: triage runs the rules on the book.
"""

from __future__ import annotations

from uw_synth.inputs import APPETITE_RULES

from app import approval
from app.enums import ConfigKind, Decision, RoleKey, VersionOrigin
from app.rules import versions
from app.rules.loader import load_rules_file
from app.seed.context import SeedContext


def run(context: SeedContext) -> None:
    db = context.db
    owner = context.holder(RoleKey.CONFIGURATION_OWNER)
    approver = context.holder(RoleKey.CONFIGURATION_APPROVER)
    version = load_rules_file(
        db,
        owner,
        ConfigKind.APPETITE_RULES,
        APPETITE_RULES.read_bytes(),
        APPETITE_RULES.name,
        origin=VersionOrigin.SEED,
    )
    versions.decide_all(db, owner, version, Decision.CONFIRMED)
    submitted = approval.submit(db, owner, version, "The expected rules from the appetite grid")
    approval.approve(db, approver, version, expected_round=submitted.round)
    db.flush()
