"""document: the model's classification kept beside a person's choice (depth contract DP20)

`classified_as` is the type the model answered; `type_set_by_user_id` is the person who
set the type, when one did. Both are filled from the classification each document
already holds: a person's choice keeps the earlier answer under `previous`, so the
model's is the first one in that chain not made by a person.

Revision ID: 0017
Revises: 0016
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TYPES = ("broker_email", "application", "statement_of_values", "loss_run", "other", "unknown")


def _model_answer(classification: dict[str, Any] | None) -> str | None:
    seen = 0
    while isinstance(classification, dict) and seen < 50:
        if classification.get("by") != "user":
            kind = classification.get("type")
            return kind if kind in _TYPES else None
        classification = classification.get("previous")
        seen += 1
    return None


def upgrade() -> None:
    op.add_column(
        "document",
        sa.Column(
            "classified_as",
            sa.Enum(
                *_TYPES,
                name="document_classified_as",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=True,
        ),
    )
    op.add_column("document", sa.Column("type_set_by_user_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        op.f("fk_document_type_set_by_user_id_app_user"),
        "document",
        "app_user",
        ["type_set_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )

    bind = op.get_bind()
    document = sa.table(
        "document",
        sa.column("id", sa.UUID()),
        sa.column("classification", sa.JSON()),
        sa.column("classified_as", sa.String()),
        sa.column("type_set_by_user_id", sa.UUID()),
    )
    user = sa.table("app_user", sa.column("id", sa.UUID()))
    users = {str(row.id) for row in bind.execute(sa.select(user.c.id))}
    rows = bind.execute(
        sa.select(document.c.id, document.c.classification).where(
            document.c.classification.is_not(None)
        )
    ).all()
    for row in rows:
        classification = row.classification
        set_by = classification.get("user_id") if classification.get("by") == "user" else None
        values = {
            "classified_as": _model_answer(classification),
            "type_set_by_user_id": set_by if set_by in users else None,
        }
        if any(values.values()):
            bind.execute(sa.update(document).where(document.c.id == row.id).values(**values))


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_document_type_set_by_user_id_app_user"), "document", type_="foreignkey"
    )
    op.drop_column("document", "type_set_by_user_id")
    op.drop_column("document", "classified_as")
