"""the appetite tier, the score and the likelihood to bind: the records (depth contract 20.2)

`rule.outcome` gains `consider` and `na`. `score.tier` and `replay_result.tier` gain the
appetite guide's four tiers and keep the earlier words, which a score kept under structure
1 goes on holding. `score.structure` and `score_settings.structure` (1 or 2); under
structure 2 the settings hold `components` and `tier_values` in place of the three weights
and the tier points. `spotted_flag.colour` (red for every row there is) and
`guide_note.colour` (a "look for" only). Every row there is keeps its meaning:
structure 1, red.

The way down goes with what 0032 cannot hold, as 0031 does, since the seed, the tests and
`make reseed` go down to base on a seeded database: scores and replay results of structure
2, score settings versions of structure 2 with their approval rounds, green spotted flags,
green "look for" notes and playbook rules that return `prefer`. A replay run goes whole
when it names settings of structure 2 or holds a result of a new tier, and a calibration
memo that names it goes with it, so the earlier code writes that week's memo again. A
`consider` or `na` rule becomes the `comment` it was. Where no approved score settings
remain, the latest superseded version is approved again, so triage can run. No earlier
score is made current again: a score stands with the rule evaluation and decision basis it
was worked out from, which a migration cannot put back together, so a submission whose
current score went has none until a person re-scores, which reaches the submissions still
cleared, triaged or in review; a file already handed off or ended keeps none, so a database
to be kept at 0032 is backed up before it goes down.

Revision ID: 0033
Revises: 0032
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OUTCOMES = ["decline", "flag", "prefer", "comment", "recommend"]
_NEW_OUTCOMES = ["consider", "na"]
_TIERS = ["attractive", "caution", "adverse", "none"]
_NEW_TIERS = ["preferred", "considered", "undesirable", "na"]
_WEIGHTS = ["weight_appetite", "weight_profitability", "weight_hit_ratio"]

_STRUCTURE_2_SETTINGS = "SELECT version_id FROM score_settings WHERE structure = 2"
_NUMBERS_OF_STRUCTURE = (
    "(structure = 1 AND weight_appetite IS NOT NULL AND weight_profitability IS NOT NULL"
    " AND weight_hit_ratio IS NOT NULL"
    " AND tier_points IS NOT NULL AND jsonb_typeof(tier_points) = 'object'"
    " AND components IS NULL AND tier_values IS NULL)"
    " OR (structure = 2"
    " AND components IS NOT NULL AND jsonb_typeof(components) = 'array'"
    " AND tier_values IS NOT NULL AND jsonb_typeof(tier_values) = 'object'"
    " AND weight_appetite IS NULL AND weight_profitability IS NULL"
    " AND weight_hit_ratio IS NULL AND tier_points IS NULL)"
)
_GONE_SCORES = (
    f"SELECT id FROM score WHERE structure = 2 OR settings_version_id IN ({_STRUCTURE_2_SETTINGS})"
)
_GONE_RUNS = (
    "SELECT id FROM replay_run WHERE versions->>'score_settings' IN"
    f" (SELECT version_id::text FROM ({_STRUCTURE_2_SETTINGS}) AS s)"
    " OR EXISTS (SELECT 1 FROM replay_result r WHERE r.run_id = replay_run.id"
    " AND r.tier IN ('preferred', 'considered', 'undesirable', 'na'))"
)
_GREEN_PLAYBOOK_RULES = (
    "SELECT r.id FROM rule r JOIN config_version v ON v.id = r.version_id"
    " WHERE v.kind = 'playbook' AND r.outcome = 'prefer'"
)


def _check(table: str, column: str, name: str, values: Sequence[str]) -> None:
    """Replace the CHECK constraint that limits `column` to a vocabulary's values."""
    listed = ", ".join(f"'{v}'" for v in values)
    op.drop_constraint(op.f(f"ck_{table}_{name}"), table, type_="check")
    op.create_check_constraint(op.f(f"ck_{table}_{name}"), table, f"{column} IN ({listed})")


def _colour() -> sa.Enum:
    return sa.Enum(
        "red", "green", name="flag_colour", native_enum=False, create_constraint=True, length=40
    )


def upgrade() -> None:
    _check("rule", "outcome", "rule_outcome", [*_OUTCOMES, *_NEW_OUTCOMES])
    _check("score", "tier", "tier", [*_NEW_TIERS, *_TIERS])
    _check("replay_result", "tier", "tier", [*_NEW_TIERS, *_TIERS])

    op.add_column(
        "score", sa.Column("structure", sa.SmallInteger(), server_default="1", nullable=False)
    )
    op.create_check_constraint(op.f("ck_score_structure"), "score", "structure IN (1, 2)")
    op.create_check_constraint(
        op.f("ck_score_tier_of_structure"),
        "score",
        "(structure = 1 AND tier IN ('attractive', 'caution', 'adverse', 'none'))"
        " OR (structure = 2 AND tier IN ('preferred', 'considered', 'undesirable', 'na',"
        " 'none'))",
    )

    op.add_column(
        "score_settings",
        sa.Column("structure", sa.SmallInteger(), server_default="1", nullable=False),
    )
    op.add_column(
        "score_settings",
        sa.Column(
            "components",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()),
            nullable=True,
        ),
    )
    op.add_column(
        "score_settings",
        sa.Column(
            "tier_values",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()),
            nullable=True,
        ),
    )
    for column in _WEIGHTS:
        op.alter_column(
            "score_settings",
            column,
            existing_type=sa.NUMERIC(precision=6, scale=2),
            nullable=True,
        )
    op.alter_column(
        "score_settings",
        "tier_points",
        existing_type=postgresql.JSONB(astext_type=sa.Text()),
        nullable=True,
    )
    op.create_check_constraint(
        op.f("ck_score_settings_structure"), "score_settings", "structure IN (1, 2)"
    )
    op.create_check_constraint(
        op.f("ck_score_settings_numbers_of_structure"),
        "score_settings",
        _NUMBERS_OF_STRUCTURE,
    )

    op.add_column(
        "spotted_flag",
        sa.Column("colour", _colour(), server_default="red", nullable=False),
    )

    op.add_column("guide_note", sa.Column("colour", _colour(), nullable=True))
    op.create_check_constraint(
        op.f("ck_guide_note_colour_only_on_look_for"),
        "guide_note",
        "colour IS NULL OR kind = 'look_for'",
    )


def downgrade() -> None:
    # What 0032 cannot hold goes first, in the order that leaves nothing pointing at a
    # removed row. A Considered or N/A rule was a Note before, and goes back to one.
    op.execute(
        "DELETE FROM calibration_memo m WHERE CASE WHEN jsonb_typeof(m.sections) = 'array'"
        " THEN EXISTS (SELECT 1 FROM jsonb_array_elements(m.sections) AS part"
        f" WHERE part->>'open_book_replay_id' IN (SELECT id::text FROM ({_GONE_RUNS}) AS g)"
        f" OR part->>'closed_history_replay_id' IN (SELECT id::text FROM ({_GONE_RUNS}) AS g))"
        " ELSE false END"
    )
    op.execute(f"DELETE FROM replay_run WHERE id IN ({_GONE_RUNS})")
    op.execute(
        f"DELETE FROM feedback WHERE subject_type = 'score' AND subject_id IN ({_GONE_SCORES})"
    )
    op.execute(f"DELETE FROM score WHERE id IN ({_GONE_SCORES})")
    op.execute(f"DELETE FROM approval WHERE version_id IN ({_STRUCTURE_2_SETTINGS})")
    op.execute(
        "UPDATE custom_field SET proposed_in_version_id = NULL, source_message_id = NULL"
        f" WHERE proposed_in_version_id IN ({_STRUCTURE_2_SETTINGS})"
    )
    op.execute(
        "UPDATE config_version SET based_on_version_id = NULL"
        f" WHERE based_on_version_id IN ({_STRUCTURE_2_SETTINGS})"
    )
    op.execute(f"DELETE FROM config_version WHERE id IN ({_STRUCTURE_2_SETTINGS})")
    op.execute(
        "UPDATE config_version SET status = 'approved' WHERE id IN ("
        " SELECT DISTINCT ON (v.organisation_id) v.id FROM config_version v"
        " WHERE v.kind = 'score_settings' AND v.status = 'superseded'"
        " AND NOT EXISTS (SELECT 1 FROM config_version a"
        " WHERE a.organisation_id = v.organisation_id AND a.kind = 'score_settings'"
        " AND a.status = 'approved')"
        " ORDER BY v.organisation_id, v.number DESC)"
    )
    op.execute("DELETE FROM spotted_flag WHERE colour = 'green'")
    op.execute("DELETE FROM guide_note WHERE colour = 'green'")
    op.execute(
        "UPDATE rule SET carried_from_rule_id = NULL"
        f" WHERE carried_from_rule_id IN ({_GREEN_PLAYBOOK_RULES})"
    )
    gone_results = f"SELECT id FROM rule_result WHERE rule_id IN ({_GREEN_PLAYBOOK_RULES})"
    op.execute(
        "UPDATE endorsement_selection SET rule_result_id = NULL"
        f" WHERE rule_result_id IN ({gone_results})"
    )
    op.execute(f"DELETE FROM rule_result WHERE rule_id IN ({_GREEN_PLAYBOOK_RULES})")
    op.execute(f"DELETE FROM rule WHERE id IN ({_GREEN_PLAYBOOK_RULES})")
    op.execute("UPDATE rule SET outcome = 'comment' WHERE outcome IN ('consider', 'na')")

    op.drop_constraint(op.f("ck_guide_note_colour_only_on_look_for"), "guide_note", type_="check")
    op.drop_column("guide_note", "colour")

    op.drop_column("spotted_flag", "colour")

    op.drop_constraint(
        op.f("ck_score_settings_numbers_of_structure"), "score_settings", type_="check"
    )
    op.drop_constraint(op.f("ck_score_settings_structure"), "score_settings", type_="check")
    op.alter_column(
        "score_settings",
        "tier_points",
        existing_type=postgresql.JSONB(astext_type=sa.Text()),
        nullable=False,
    )
    for column in _WEIGHTS:
        op.alter_column(
            "score_settings",
            column,
            existing_type=sa.NUMERIC(precision=6, scale=2),
            nullable=False,
        )
    op.drop_column("score_settings", "tier_values")
    op.drop_column("score_settings", "components")
    op.drop_column("score_settings", "structure")

    op.drop_constraint(op.f("ck_score_tier_of_structure"), "score", type_="check")
    op.drop_constraint(op.f("ck_score_structure"), "score", type_="check")
    op.drop_column("score", "structure")

    _check("replay_result", "tier", "tier", _TIERS)
    _check("score", "tier", "tier", _TIERS)
    _check("rule", "outcome", "rule_outcome", _OUTCOMES)
