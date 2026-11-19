"""technical lead: a role that reads suggestions and feedback and no submission

Depth contract section 2. Every organisation gets the role, titled "Technical lead";
its title is data like every role's. The seed adds one person in it.

Revision ID: 0011
Revises: 0010
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ROLES_OLD = (
    "underwriter", "underwriting_assistant", "underwriting_manager", "pricing_actuary",
    "administrator", "configuration_owner", "configuration_approver",
)  # fmt: skip
_ROLES_NEW = (*_ROLES_OLD, "technical_lead")


def _check(roles: Sequence[str]) -> None:
    listed = ", ".join(f"'{r}'" for r in roles)
    op.drop_constraint(op.f("ck_role_role_key"), "role", type_="check")
    op.create_check_constraint(op.f("ck_role_role_key"), "role", f"key IN ({listed})")


def upgrade() -> None:
    _check(_ROLES_NEW)
    op.execute(
        """
        INSERT INTO role (id, organisation_id, key, name, description)
        SELECT gen_random_uuid(), o.id, 'technical_lead', 'Technical lead',
               'Builds and maintains the workbench; reads suggestions and feedback'
        FROM organisation o
        WHERE NOT EXISTS (
            SELECT 1 FROM role r WHERE r.organisation_id = o.id AND r.key = 'technical_lead'
        )
        """
    )


def downgrade() -> None:
    op.execute(
        "DELETE FROM user_role WHERE role_id IN (SELECT id FROM role WHERE key = 'technical_lead')"
    )
    op.execute("DELETE FROM role WHERE key = 'technical_lead'")
    _check(_ROLES_OLD)
