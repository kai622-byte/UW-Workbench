"""the appetite tier, the score and the likelihood to bind: the estimated mark and a replay's structure
(depth contract 20.2)

- `fact.estimated`: a person gave the value as their own estimate (T8). Not null, false by
  default, and only on a fact whose source is a person.
- `replay_run.structure`: the structure its chosen side was worked out under, 1 or 2,
  1 by default: a run whose results are all unknown could not otherwise be told from one
  of the earlier structure.

Going down, every replay run of structure 2 goes, with any weekly calibration memo that
names one, so that 0033, which goes down after this, meets no run it cannot recognise and
no memo is left naming a run that is gone; then both columns are dropped. A premium a
person gave as an estimate keeps its value and loses its mark: the earlier schema holds no
mark, and the value stands as the person's.

Revision ID: 0034
Revises: 0033
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_RUNS_OF_2 = "SELECT id FROM replay_run WHERE structure = 2"


def upgrade() -> None:
    op.add_column(
        "fact", sa.Column("estimated", sa.Boolean(), server_default="false", nullable=False)
    )
    op.create_check_constraint(
        op.f("ck_fact_estimated_by_a_person"), "fact", "NOT estimated OR source_type = 'user'"
    )
    op.add_column(
        "replay_run",
        sa.Column("structure", sa.SmallInteger(), server_default="1", nullable=False),
    )
    op.create_check_constraint(op.f("ck_replay_run_structure"), "replay_run", "structure IN (1, 2)")


def downgrade() -> None:
    op.execute(
        "DELETE FROM calibration_memo m WHERE CASE WHEN jsonb_typeof(m.sections) = 'array'"
        " THEN EXISTS (SELECT 1 FROM jsonb_array_elements(m.sections) AS part"
        f" WHERE part->>'open_book_replay_id' IN (SELECT id::text FROM ({_RUNS_OF_2}) AS g)"
        f" OR part->>'closed_history_replay_id' IN (SELECT id::text FROM ({_RUNS_OF_2}) AS g))"
        " ELSE false END"
    )
    op.execute(f"DELETE FROM replay_run WHERE id IN ({_RUNS_OF_2})")
    op.drop_constraint(op.f("ck_replay_run_structure"), "replay_run", type_="check")
    op.drop_column("replay_run", "structure")
    op.drop_constraint(op.f("ck_fact_estimated_by_a_person"), "fact", type_="check")
    op.drop_column("fact", "estimated")
