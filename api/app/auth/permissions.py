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


class Permission(StrEnum):
    SUBMISSION_READ = "submission:read"
    SUBMISSION_ASSIGN = "submission:assign"  # assign to any underwriter
    SUBMISSION_CLAIM = "submission:claim"  # assign to yourself
    SUBMISSION_NOTE = "submission:note"
    USER_READ = "user:read"  # full user list with roles and authority limits
    # Upload emails, resolve the intake queue, reclassify and re-read documents.
    INTAKE_MANAGE = "intake:manage"
    FACT_REVIEW = "fact:review"  # confirm or override extracted values
    # Delete any received email, not only one you uploaded yourself.
    INTAKE_DELETE_ANY = "intake:delete_any"


GRANTS: dict[Permission, frozenset[RoleKey]] = {
    Permission.SUBMISSION_READ: frozenset({_UW, _UA, _MGR, _ACT, _ADM}),
    Permission.SUBMISSION_ASSIGN: frozenset({_MGR}),
    Permission.SUBMISSION_CLAIM: frozenset({_UW}),
    Permission.SUBMISSION_NOTE: frozenset({_UW, _UA, _MGR}),
    Permission.USER_READ: frozenset({_MGR, _ADM}),
    Permission.INTAKE_MANAGE: frozenset({_UW, _UA, _MGR}),
    Permission.FACT_REVIEW: frozenset({_UW, _UA, _MGR}),
    Permission.INTAKE_DELETE_ANY: frozenset({_MGR}),
}


def has_permission(roles: set[RoleKey], permission: Permission) -> bool:
    return bool(roles & GRANTS[permission])


def permissions_for(roles: set[RoleKey]) -> list[Permission]:
    return [p for p in Permission if has_permission(roles, p)]
