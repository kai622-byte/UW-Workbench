"""agent_run.definition_id may be empty (depth contract 17, point 11, the owner, 23 November 2026)

The endpoint commits a run before its work gives the platform the definition (A10, A11),
so the first run of an agent in an organisation, and the first after the definition
changes, has no definition row to name yet. `definition_id` may be empty while the run is
working, and stays empty on a run that failed there (its failure says why); a run that
ended otherwise names one (`ck_agent_run_defined_when_ran`).

Revision ID: 0032
Revises: 0031
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("agent_run", "definition_id", existing_type=sa.UUID(), nullable=True)
    op.create_check_constraint(
        op.f("ck_agent_run_defined_when_ran"),
        "agent_run",
        "status IN ('working', 'failed') OR definition_id IS NOT NULL",
    )


def downgrade() -> None:
    # A run without a definition cannot be given one back: refuse rather than delete it.
    empty = (
        op.get_bind()
        .execute(sa.text("SELECT count(*) FROM agent_run WHERE definition_id IS NULL"))
        .scalar_one()
    )
    if empty:
        raise RuntimeError(
            f"cannot downgrade 0032: {empty} agent_run row(s) have no definition_id; "
            "remove or fill them first"
        )
    op.drop_constraint(op.f("ck_agent_run_defined_when_ran"), "agent_run", type_="check")
    op.alter_column("agent_run", "definition_id", existing_type=sa.UUID(), nullable=False)
