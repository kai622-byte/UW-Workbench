"""Which role may do what. The single source of truth for role checks.

Endpoints declare the permission they need with `require(Permission.X)`; the
allowed-actions list on each submission is computed from the same table, so the
screens can never offer something the API would refuse.
"""

from __future__ import annotations

from enum import StrEnum

from app.enums import RoleKey

_UW = RoleKey.UNDERWRITER
_UA = RoleKey.UNDERWRITING_ASSISTANT
_MGR = RoleKey.UNDERWRITING_MANAGER
_ACT = RoleKey.PRICING_ACTUARY
_ADM = RoleKey.ADMINISTRATOR
_CUO = RoleKey.CONFIGURATION_OWNER
_HPC = RoleKey.CONFIGURATION_APPROVER
_TEC = RoleKey.TECHNICAL_LEAD


class Permission(StrEnum):
    """Every permission in the whole-path contract (section 2) and the depth contract
    (section 2). A permission no lane has
    built yet shows nothing: its actions and routes arrive with their lanes."""

    SUBMISSION_READ = "submission:read"
    SUBMISSION_ASSIGN = "submission:assign"  # assign to any underwriter
    SUBMISSION_CLAIM = "submission:claim"  # assign to yourself
    SUBMISSION_NOTE = "submission:note"
    USER_READ = "user:read"  # full user list with roles and authority limits
    # Upload emails, resolve the intake queue, add a broker to the list of brokers,
    # reclassify and re-read documents.
    INTAKE_MANAGE = "intake:manage"
    FACT_REVIEW = "fact:review"  # confirm, correct or enter values
    # Delete any received email, not only one you uploaded yourself.
    INTAKE_DELETE_ANY = "intake:delete_any"
    CLEARANCE_RESOLVE = "clearance:resolve"  # resolve a flag; set or clear the renewal mark
    TRIAGE_DECIDE = "triage:decide"  # move on to review, decline, withdraw
    TRIAGE_RESCORE = "triage:rescore"  # re-score one or all open submissions
    TRIAGE_SEND_ON = "triage:send_on"  # send on a submission that needs information
    OUTSIDE_DATA_REQUEST = "outside_data:request"  # ask a source; refresh; hide a finding
    SUMMARY_WRITE = "summary:write"  # have the summary written again
    FEEDBACK_GIVE = "feedback:give"  # thumbs up or down on a score, summary or finding
    HANDOFF_DECIDE = "handoff:decide"  # adjust endorsements; hand off ready for rating
    OUTCOME_RECORD = "outcome:record"  # record quoted, bound, lost or withdrawn
    CONFIG_READ = "config:read"  # the configuration owner's view, read only
    # Draft, upload, decide rules, add fields, load tables, set targets, submit.
    CONFIG_EDIT = "config:edit"
    CONFIG_APPROVE = "config:approve"  # approve or return a submitted version
    INGESTION_MANAGE = "ingestion:manage"  # senders and their keys
    PORTFOLIO_READ = "portfolio:read"
    # The depth contract (section 2), declared at once so no later part changes this file.
    CLEARANCE_REVOKE = "clearance:revoke"  # revoke an escalated clearance
    FACTORS_LOAD = "factors:load"  # load the development and trend factors
    ASSIGNMENT_MANAGE = "assignment:manage"  # keep the assignment rules
    OUTCOME_IMPORT = "outcome:import"  # load an outcome import; settle its unmatched rows
    SUGGESTION_GIVE = "suggestion:give"  # write a suggestion about the workbench
    SUGGESTION_READ = "suggestion:read"  # read every suggestion
    FEEDBACK_READ = "feedback:read"  # read feedback, for a role without the configuration view
    OPERATIONS_READ = "operations:read"  # the operations views over the event record
    CLOCK_SET = "clock:set"  # set "today" on a review link (DP17)
    # Depth contract section 17: start an underwriter agent; hide or show its finding.
    AGENT_RUN = "agent:run"
    BROKER_REMOVE = "broker:remove"  # remove a broker nothing refers to from the list of brokers


GRANTS: dict[Permission, frozenset[RoleKey]] = {
    Permission.SUBMISSION_READ: frozenset({_UW, _UA, _MGR, _ACT, _ADM, _CUO, _HPC}),
    Permission.SUBMISSION_ASSIGN: frozenset({_MGR, _CUO}),
    Permission.SUBMISSION_CLAIM: frozenset({_UW}),
    Permission.SUBMISSION_NOTE: frozenset({_UW, _UA, _MGR, _CUO}),
    Permission.USER_READ: frozenset({_MGR, _ADM, _CUO}),
    Permission.INTAKE_MANAGE: frozenset({_UW, _UA, _MGR}),
    Permission.FACT_REVIEW: frozenset({_UW, _UA, _MGR}),
    Permission.INTAKE_DELETE_ANY: frozenset({_MGR}),
    Permission.CLEARANCE_RESOLVE: frozenset({_UW, _UA, _MGR}),
    Permission.TRIAGE_DECIDE: frozenset({_UW, _MGR}),
    Permission.TRIAGE_RESCORE: frozenset({_MGR, _CUO}),
    Permission.TRIAGE_SEND_ON: frozenset({_MGR, _CUO}),
    Permission.OUTSIDE_DATA_REQUEST: frozenset({_UW, _UA, _MGR}),
    Permission.SUMMARY_WRITE: frozenset({_UW, _UA, _MGR}),
    Permission.FEEDBACK_GIVE: frozenset({_UW, _UA, _MGR, _CUO}),
    Permission.HANDOFF_DECIDE: frozenset({_UW, _MGR}),
    Permission.OUTCOME_RECORD: frozenset({_UW, _UA, _MGR}),
    Permission.CONFIG_READ: frozenset({_MGR, _ACT, _CUO, _HPC}),
    Permission.CONFIG_EDIT: frozenset({_CUO}),
    Permission.CONFIG_APPROVE: frozenset({_HPC}),
    Permission.INGESTION_MANAGE: frozenset({_ADM}),
    Permission.PORTFOLIO_READ: frozenset({_MGR, _ACT, _CUO, _HPC}),
    Permission.CLEARANCE_REVOKE: frozenset({_CUO, _HPC}),
    Permission.FACTORS_LOAD: frozenset({_ACT}),
    Permission.ASSIGNMENT_MANAGE: frozenset({_MGR}),
    Permission.OUTCOME_IMPORT: frozenset({_MGR, _CUO}),
    Permission.SUGGESTION_GIVE: frozenset({_UW, _UA, _MGR, _ACT, _ADM, _CUO, _HPC, _TEC}),
    Permission.SUGGESTION_READ: frozenset({_CUO, _HPC, _TEC}),
    Permission.FEEDBACK_READ: frozenset({_TEC}),
    Permission.OPERATIONS_READ: frozenset({_MGR, _ACT, _CUO, _HPC}),
    Permission.CLOCK_SET: frozenset({_ADM}),
    Permission.AGENT_RUN: frozenset({_UW, _UA, _MGR}),
    Permission.BROKER_REMOVE: frozenset({_CUO, _HPC}),
}


def has_permission(roles: set[RoleKey], permission: Permission) -> bool:
    return bool(roles & GRANTS[permission])


def permissions_for(roles: set[RoleKey]) -> list[Permission]:
    return [p for p in Permission if has_permission(roles, p)]
