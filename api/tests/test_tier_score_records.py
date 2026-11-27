"""The records of the appetite tier, the score and the likelihood to bind (depth contract 20.2):
migration 0033, its constraints, the widened vocabularies and their words, and the seed
writing structure 2. The tests that go down through 0033 end by rebuilding and seeding
the database again: the seeded book is of structure 2, which the earlier schema cannot
hold, and the tests after them need it."""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from alembic import command
from app.enums import (
    ConfigKind,
    FlagColour,
    GuideNoteKind,
    RuleOutcome,
    RuleSubject,
    ScoreComponent,
    Tier,
    VersionOrigin,
    VersionStatus,
)
from app.models import (
    ConfigVersion,
    GuideNote,
    Organisation,
    Rule,
    Score,
    ScoreSettings,
)
from app.portfolio import filters, views
from app.rules.wording import OUTCOME_WORDS, outcome_label
from app.seed import _alembic_config
from app.triage import memo, tiers
from app.triage import settings as score_settings
from sqlalchemy import JSON, Engine, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from uw_synth import Dataset

NEW_TIERS = (Tier.PREFERRED, Tier.CONSIDERED, Tier.UNDESIRABLE, Tier.NA)
EARLIER_TIERS = (Tier.ATTRACTIVE, Tier.CAUTION, Tier.ADVERSE, Tier.NONE)
GUIDE_WORDS = {
    Tier.PREFERRED: "Preferred",
    Tier.CONSIDERED: "Considered",
    Tier.UNDESIRABLE: "Undesirable",
    Tier.NA: "N/A",
}


# -- helpers ---------------------------------------------------------------------------


def _org(db: Session) -> uuid.UUID:
    return db.scalars(select(Organisation.id)).one()


def _refused(db: Session, add: Callable[[], object]) -> None:
    """The database refuses what `add` writes; the test's session carries on after it."""
    with pytest.raises(IntegrityError), db.begin_nested():
        add()
        db.flush()


def _accepted(db: Session, add: Callable[[], object]) -> None:
    with db.begin_nested():
        add()
        db.flush()


def _settings_version(db: Session) -> ConfigVersion:
    org = _org(db)
    number = (
        db.scalar(
            select(func.max(ConfigVersion.number)).where(
                ConfigVersion.organisation_id == org,
                ConfigVersion.kind == ConfigKind.SCORE_SETTINGS,
            )
        )
        or 0
    ) + 1
    version = ConfigVersion(
        organisation_id=org,
        kind=ConfigKind.SCORE_SETTINGS,
        number=number,
        status=VersionStatus.DRAFT,
        origin=VersionOrigin.MANUAL,
    )
    db.add(version)
    db.flush()
    return version


def _settings(version: ConfigVersion, **given: Any) -> ScoreSettings:
    values: dict[str, Any] = {
        "organisation_id": version.organisation_id,
        "version_id": version.id,
        "weight_appetite": Decimal(50),
        "weight_profitability": Decimal(30),
        "weight_hit_ratio": Decimal(20),
        "points_prefer": Decimal(10),
        "points_flag": Decimal(15),
        "tier_points": {"1": "90"},
        "hit_ratio_k": Decimal(10),
        "hit_ratio_min_quotes": 5,
    }
    values.update(given)
    return ScoreSettings(**values)


STRUCTURE_2: dict[str, Any] = {
    "structure": 2,
    "weight_appetite": None,
    "weight_profitability": None,
    "weight_hit_ratio": None,
    "tier_points": None,
    "components": [{"key": ScoreComponent.FLAGS.value, "on": True, "weight": "100"}],
    "tier_values": {"preferred": "3", "considered": "2", "undesirable": "1"},
}


def _look_for(db: Session, kind: GuideNoteKind) -> GuideNote:
    return db.scalars(
        select(GuideNote).where(GuideNote.kind == kind).order_by(GuideNote.id).limit(1)
    ).one()


def _current_score(db: Session) -> Score:
    return db.scalars(
        select(Score).where(Score.is_current).order_by(Score.computed_at, Score.id).limit(1)
    ).one()


# -- the migration ---------------------------------------------------------------------


def _scalar(engine: Engine, sql: str) -> Any:
    with engine.connect() as connection:
        return connection.execute(text(sql)).scalar()


def _column_exists(engine: Engine, table: str, column: str) -> bool:
    return bool(
        _scalar(
            engine,
            "SELECT count(*) FROM information_schema.columns"
            f" WHERE table_name = '{table}' AND column_name = '{column}'",
        )
    )


def _check_of(engine: Engine, name: str) -> str:
    return str(
        _scalar(
            engine, f"SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = '{name}'"
        )
    )


def _rebuild(engine: Engine, dataset: Dataset) -> None:
    """Rebuild and seed again, as `test_migrations` does, so later tests see the book."""
    from app.seed import seed

    config = _alembic_config()
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    with Session(engine) as session:
        seed(session, dataset)
        session.commit()


_KEPT = ("spotted_flag", "guide_note", "fact", "rule")


def test_0033_goes_down_and_up_on_the_seeded_book_and_its_rows_keep_their_meaning(
    engine: Engine, dataset: Dataset
) -> None:
    """A spotted flag written at 0032 takes red; the way down drops the columns and the new
    words, keeps every row the earlier schema can hold with its meaning (a Considered or
    N/A rule as the note it was), and takes the seeded scores and settings of structure 2."""
    config = _alembic_config()
    before = {table: _scalar(engine, f"SELECT count(*) FROM {table}") for table in _KEPT}
    assert all(before[t] for t in ("guide_note", "fact", "rule"))
    tiers_held = _scalar(engine, "SELECT count(*) FROM rule WHERE outcome IN ('consider', 'na')")
    assert tiers_held, "the seeded appetite rules hold Considered and N/A"
    flag: Any = None
    colour: Any = None
    # A premium a person gave as an estimate: the way down keeps its value, not its mark.
    with engine.begin() as c:
        estimate = c.execute(
            text(
                "INSERT INTO fact (id, organisation_id, submission_id, subject_type, subject_id,"
                " field, value, source_type, source_user_id, confidence, status,"
                " reviewed_by_user_id, reviewed_at, estimated)"
                " SELECT gen_random_uuid(), s.organisation_id, s.id, 'submission', s.id,"
                " 'requested_coverage.' || s.lines[1] || '.expiring_premium', '\"12345.00\"',"
                " 'user', u.id, 1, 'confirmed', u.id, now(), true"
                " FROM submission s, app_user u ORDER BY s.reference, u.email LIMIT 1"
                " RETURNING id"
            )
        ).scalar_one()
    try:
        command.downgrade(config, "0032")
        assert _scalar(engine, f"SELECT value FROM fact WHERE id = '{estimate}'") == "12345.00"
        with engine.begin() as c:
            flag = c.execute(
                text(
                    "INSERT INTO spotted_flag (id, organisation_id, submission_id, version_id,"
                    " passage_id, document_id, quote, evidence, statement, model,"
                    " prompt_version, status, is_current)"
                    " SELECT gen_random_uuid(), d.organisation_id, d.submission_id,"
                    " p.version_id, p.id, d.id, 'a quote', 'verified', 'a statement', 'test',"
                    " 'test', 'recorded', false FROM document d, guide_passage p"
                    " WHERE d.submission_id IS NOT NULL ORDER BY d.id, p.id LIMIT 1"
                    " RETURNING id"
                )
            ).scalar_one()
        for table, column in (
            ("score", "structure"),
            ("score_settings", "structure"),
            ("score_settings", "components"),
            ("score_settings", "tier_values"),
            ("spotted_flag", "colour"),
            ("guide_note", "colour"),
        ):
            assert not _column_exists(engine, table, column), (table, column)
        tier_check = _check_of(engine, "ck_score_tier")
        assert "preferred" not in tier_check and "attractive" in tier_check
        outcome_check = _check_of(engine, "ck_rule_rule_outcome")
        assert "consider" not in outcome_check
        assert (
            _scalar(
                engine,
                "SELECT is_nullable FROM information_schema.columns"
                " WHERE table_name = 'score_settings' AND column_name = 'weight_appetite'",
            )
            == "NO"
        )
        assert _scalar(engine, "SELECT count(*) FROM score") == 0
        assert _scalar(engine, "SELECT count(*) FROM score_settings") == 0
        command.upgrade(config, "head")
        colour = _scalar(engine, f"SELECT colour FROM spotted_flag WHERE id = '{flag}'")
        with engine.begin() as c:
            c.execute(text("DELETE FROM spotted_flag WHERE id = :id"), {"id": flag})
        assert colour == "red"
        assert _scalar(engine, f"SELECT value FROM fact WHERE id = '{estimate}'") == "12345.00"
        assert _scalar(engine, f"SELECT estimated FROM fact WHERE id = '{estimate}'") is False
        with engine.begin() as c:
            c.execute(text("DELETE FROM fact WHERE id = :id"), {"id": estimate})
        after = {table: _scalar(engine, f"SELECT count(*) FROM {table}") for table in _KEPT}
        assert after == before
        assert _scalar(engine, "SELECT count(*) FROM rule WHERE outcome IN ('consider', 'na')") == 0
        assert _scalar(engine, "SELECT count(*) FROM spotted_flag WHERE colour <> 'red'") == 0
        assert _scalar(engine, "SELECT count(*) FROM guide_note WHERE colour IS NOT NULL") == 0
    finally:
        _rebuild(engine, dataset)


def _write_one_of_each_new_kind(engine: Engine, written: dict[str, Any]) -> None:
    """Rows of every kind 0032 cannot hold beside the seeded book of structure 2, a row for
    each reference the way down clears, and what the removal leaves: a superseded version
    of structure 1 to approve again, a submission whose current score goes, and one whose
    score is of structure 1 and stays."""
    with Session(engine) as db:
        earlier = _settings_version(db)
        earlier.status = VersionStatus.SUPERSEDED
        db.add(_settings(earlier))
        db.flush()
        written["approved"] = earlier.id
        db.commit()
    with engine.begin() as c:

        def one(sql: str, **params: Any) -> Any:
            return c.execute(text(sql), params).one()[0]

        notes = c.execute(
            text(
                "SELECT DISTINCT ON (outcome) id, message FROM rule"
                " WHERE outcome IN ('consider', 'na') ORDER BY outcome, id"
            )
        ).all()
        written["rules"] = {row.id: row.message for row in notes}
        assert len(written["rules"]) == 2
        v = one(
            "SELECT id FROM config_version WHERE kind = 'score_settings' AND status = 'approved'"
        )
        written["settings"] = v
        written["approval"] = one("SELECT id FROM approval WHERE version_id = :v LIMIT 1", v=v)
        written["based"] = one(
            "INSERT INTO config_version (id, organisation_id, kind, number, status, origin,"
            " based_on_version_id)"
            " SELECT gen_random_uuid(), organisation_id, kind, number + 50, 'draft', 'manual', id"
            " FROM config_version WHERE id = :v RETURNING id",
            v=v,
        )
        written["custom_field"] = one(
            "INSERT INTO custom_field (id, organisation_id, key, label, type, choices, scope,"
            " status, origin, proposed_in_version_id)"
            " SELECT gen_random_uuid(), organisation_id, 'tier_score_records_test', 'A field',"
            " 'text', '[]', 'submission', 'proposed', 'model', id"
            " FROM config_version WHERE id = :v RETURNING id",
            v=v,
        )
        single = (
            c.execute(
                text(
                    "SELECT s.id FROM score s WHERE s.is_current AND (SELECT count(*) FROM score o"
                    " WHERE o.submission_id = s.submission_id) = 1 ORDER BY s.id LIMIT 3"
                )
            )
            .scalars()
            .all()
        )
        written["score"] = single[0]
        written["displaced"] = one(
            "INSERT INTO score (id, organisation_id, submission_id, evaluation_id,"
            " settings_version_id, state, value, tier, factors, is_current, structure,"
            " computed_at)"
            " SELECT gen_random_uuid(), organisation_id, submission_id, evaluation_id,"
            " :e, 'scored', 50, 'attractive', '{}', false, 1, computed_at - interval '1 day'"
            " FROM score WHERE id = :s RETURNING id",
            e=written["approved"],
            s=written["score"],
        )
        written["control"] = single[1]
        c.execute(
            text(
                "UPDATE score SET structure = 1, tier = 'attractive', settings_version_id = :e"
                " WHERE id = :s"
            ),
            {"e": written["approved"], "s": written["control"]},
        )
        written["earlier_under_2"] = one(
            "INSERT INTO score (id, organisation_id, submission_id, evaluation_id,"
            " settings_version_id, state, value, tier, factors, is_current, structure)"
            " SELECT gen_random_uuid(), organisation_id, submission_id, evaluation_id,"
            " :v, 'scored', 50, 'attractive', '{}', false, 1"
            " FROM score WHERE id = :s RETURNING id",
            v=v,
            s=single[2],
        )
        written["feedback"] = one(
            "INSERT INTO feedback (id, organisation_id, user_id, subject_type, subject_id,"
            " verdict, created_at, updated_at)"
            " SELECT gen_random_uuid(), s.organisation_id, u.id, 'score', s.id, 'up', now(),"
            " now() FROM score s, app_user u WHERE s.id = :s ORDER BY u.email LIMIT 1"
            " RETURNING id",
            s=written["score"],
        )
        submissions = (
            c.execute(text("SELECT submission_id FROM score WHERE is_current ORDER BY id LIMIT 2"))
            .scalars()
            .all()
        )

        def run(versions: str) -> Any:
            return one(
                "INSERT INTO replay_run (id, organisation_id, versions, scope, status, counts)"
                " SELECT gen_random_uuid(), organisation_id, CAST(:versions AS jsonb), scope,"
                " status, '{}' FROM replay_run ORDER BY id LIMIT 1 RETURNING id",
                versions=versions,
            )

        def result(run_id: Any, submission: Any, tier: str) -> Any:
            return one(
                "INSERT INTO replay_result (id, organisation_id, run_id, submission_id, state,"
                " value, tier, factors)"
                " SELECT gen_random_uuid(), organisation_id, :r, :s, 'scored', 50, :t, '{}'"
                " FROM replay_run WHERE id = :r RETURNING id",
                r=run_id,
                s=submission,
                t=tier,
            )

        written["run_naming_2"] = run(json.dumps({"score_settings": str(v)}))
        written["result_of_run_naming_2"] = result(written["run_naming_2"], submissions[0], "none")
        written["run_with_new_tier"] = run("{}")
        written["result_new_tier"] = result(written["run_with_new_tier"], submissions[0], "na")
        written["result_none"] = result(written["run_with_new_tier"], submissions[1], "none")
        kept_run = run(json.dumps({"score_settings": str(written["approved"])}))
        written["result_kept"] = result(kept_run, submissions[0], "attractive")

        def memo(week: str, open_book: Any, closed: Any) -> Any:
            sections = [
                {
                    "key": "replays",
                    "open_book_replay_id": str(open_book),
                    "closed_history_replay_id": str(closed),
                    "rows": [],
                }
            ]
            return one(
                "INSERT INTO calibration_memo (id, organisation_id, for_week, sections)"
                " SELECT gen_random_uuid(), organisation_id, CAST(:w AS date),"
                " CAST(:s AS jsonb) FROM replay_run WHERE id = :r RETURNING id",
                w=week,
                s=json.dumps(sections),
                r=kept_run,
            )

        # A run of structure 2 whose results are all unknown: only 0034's column tells it.
        written["run_of_2"] = run("{}")
        c.execute(
            text("UPDATE replay_run SET structure = 2 WHERE id = :r"), {"r": written["run_of_2"]}
        )
        written["result_of_run_of_2"] = result(written["run_of_2"], submissions[0], "none")
        written["memo_of_2"] = memo("2001-01-15", written["run_of_2"], kept_run)
        written["memo_gone"] = memo("2001-01-01", written["run_with_new_tier"], kept_run)
        written["memo_kept"] = memo("2001-01-08", kept_run, kept_run)
        written["flag"] = one(
            "INSERT INTO spotted_flag (id, organisation_id, submission_id, version_id,"
            " passage_id, document_id, quote, evidence, statement, model, prompt_version,"
            " status, is_current, colour)"
            " SELECT gen_random_uuid(), d.organisation_id, d.submission_id, p.version_id, p.id,"
            " d.id, 'a quote', 'verified', 'a statement', 'test', 'test', 'recorded', false,"
            " 'green' FROM document d, guide_passage p WHERE d.submission_id IS NOT NULL"
            " ORDER BY d.id, p.id LIMIT 1 RETURNING id"
        )
        written["note"] = one(
            "INSERT INTO guide_note (id, organisation_id, version_id, passage_id, text, origin,"
            " decision, kind, colour)"
            " SELECT gen_random_uuid(), organisation_id, version_id, passage_id, text, origin,"
            " decision, kind, 'green' FROM guide_note WHERE kind = 'look_for'"
            " ORDER BY id LIMIT 1 RETURNING id"
        )
        copied = (
            " r.organisation_id, r.version_id, r.passage_id, r.name, r.rule_set, r.applies_to,"
            " r.line, r.conditions, r.message, r.origin, r.decision, r.edited,"
            " r.decided_by_user_id, r.decided_at"
        )
        columns = (
            " organisation_id, version_id, passage_id, name, rule_set, applies_to, line,"
            " conditions, message, origin, decision, edited, decided_by_user_id, decided_at"
        )
        written["green_rule"] = one(
            f"INSERT INTO rule (id, ordinal, outcome,{columns})"
            f" SELECT gen_random_uuid(), r.ordinal + 1000, 'prefer',{copied}"
            " FROM rule r JOIN config_version v ON v.id = r.version_id"
            " WHERE v.kind = 'playbook' ORDER BY r.id LIMIT 1 RETURNING id"
        )
        written["carried"] = one(
            f"INSERT INTO rule (id, ordinal, outcome, carried_from_rule_id,{columns})"
            f" SELECT gen_random_uuid(), r.ordinal + 1, 'flag', r.id,{copied}"
            " FROM rule r WHERE r.id = :g RETURNING id",
            g=written["green_rule"],
        )
        written["green_result"] = one(
            "INSERT INTO rule_result (id, organisation_id, evaluation_id, rule_id, result,"
            " subjects, missing_fields, facts_read)"
            " SELECT gen_random_uuid(), x.organisation_id, x.evaluation_id, :g, x.result,"
            " x.subjects, x.missing_fields, x.facts_read FROM rule_result x"
            " ORDER BY x.id LIMIT 1 RETURNING id",
            g=written["green_rule"],
        )
        selection = c.execute(
            text("SELECT id FROM endorsement_selection ORDER BY id LIMIT 1")
        ).scalar_one()
        written["selection"] = selection
        c.execute(
            text("UPDATE endorsement_selection SET rule_result_id = :r WHERE id = :id"),
            {"r": written["green_result"], "id": selection},
        )


_GONE = {
    "score": "score",
    "earlier_under_2": "score",
    "feedback": "feedback",
    "run_naming_2": "replay_run",
    "result_of_run_naming_2": "replay_result",
    "run_with_new_tier": "replay_run",
    "result_new_tier": "replay_result",
    "result_none": "replay_result",
    "settings": "config_version",
    "approval": "approval",
    "memo_gone": "calibration_memo",
    "run_of_2": "replay_run",
    "result_of_run_of_2": "replay_result",
    "memo_of_2": "calibration_memo",
    "flag": "spotted_flag",
    "note": "guide_note",
    "green_rule": "rule",
    "green_result": "rule_result",
}


def test_0034_and_0033_go_down_with_rows_of_every_new_kind_and_up_again(
    engine: Engine, dataset: Dataset
) -> None:
    """What 0032 cannot hold goes on the way down through both migrations, a replay run
    whole with any memo that names it (0034 takes a run of structure 2 whose results are
    all unknown, which 0033 could not tell); the references to it are cleared; a
    Considered or N/A rule comes back as the note it was, with its message; the superseded
    settings are approved again; no earlier score is made current, and a submission that
    lost nothing is left as it was."""
    config = _alembic_config()
    written: dict[str, Any] = {}

    def one(sql: str, **params: Any) -> Any:
        with engine.connect() as c:
            return c.execute(text(sql), params).one()

    try:
        _write_one_of_each_new_kind(engine, written)
        command.downgrade(config, "0032")
        for key, table in _GONE.items():
            assert one(f"SELECT count(*) FROM {table} WHERE id = :id", id=written[key])[0] == 0, key
        rules = {
            rule: one("SELECT outcome, message FROM rule WHERE id = :id", id=rule)
            for rule in written["rules"]
        }
        assert {rule: tuple(row) for rule, row in rules.items()} == {
            rule: ("comment", message) for rule, message in written["rules"].items()
        }
        assert one(
            "SELECT proposed_in_version_id FROM custom_field WHERE id = :id",
            id=written["custom_field"],
        ) == (None,)
        assert one(
            "SELECT based_on_version_id FROM config_version WHERE id = :id", id=written["based"]
        ) == (None,)
        assert one(
            "SELECT carried_from_rule_id FROM rule WHERE id = :id", id=written["carried"]
        ) == (None,)
        assert one(
            "SELECT rule_result_id FROM endorsement_selection WHERE id = :id",
            id=written["selection"],
        ) == (None,)

        def standing(key: str) -> tuple[Any, ...]:
            return tuple(
                one(
                    "SELECT s.is_current, (SELECT count(*) FROM score c"
                    " WHERE c.submission_id = s.submission_id AND c.is_current),"
                    " (SELECT count(*) FROM score o WHERE o.submission_id = s.submission_id)"
                    " FROM score s WHERE s.id = :id",
                    id=written[key],
                )
            )

        # Its current score went, and the earlier one is not made current again.
        assert standing("displaced") == (False, 0, 1)
        # A submission whose score is of structure 1 lost nothing and is left as it was.
        assert standing("control") == (True, 1, 1)
        assert one(
            "SELECT count(*) FROM calibration_memo WHERE id = :id", id=written["memo_kept"]
        ) == (1,)
        assert one("SELECT status FROM config_version WHERE id = :id", id=written["approved"]) == (
            "approved",
        )
    finally:
        _rebuild(engine, dataset)


# -- the constraints -------------------------------------------------------------------


def test_a_colour_goes_only_on_a_look_for(db: Session) -> None:
    note = _look_for(db, GuideNoteKind.NOTE)
    look_for = _look_for(db, GuideNoteKind.LOOK_FOR)

    def colour(row: GuideNote, value: FlagColour) -> Callable[[], None]:
        return lambda: setattr(row, "colour", value)

    _refused(db, colour(note, FlagColour.RED))
    _accepted(db, colour(look_for, FlagColour.GREEN))
    _accepted(db, colour(look_for, FlagColour.RED))
    _refused(
        db,
        lambda: db.execute(
            text("UPDATE guide_note SET colour = 'blue' WHERE id = :id"), {"id": look_for.id}
        ),
    )


def test_score_settings_hold_the_numbers_of_their_structure(db: Session) -> None:
    def add(**given: Any) -> Callable[[], None]:
        return lambda: db.add(_settings(_settings_version(db), **given))

    _accepted(db, add())
    _accepted(db, add(**STRUCTURE_2))
    _refused(db, add(**{**STRUCTURE_2, "components": None}))
    _refused(db, add(**{**STRUCTURE_2, "tier_values": None}))
    _refused(db, add(**{**STRUCTURE_2, "weight_appetite": Decimal(50)}))
    _refused(db, add(**{**STRUCTURE_2, "tier_points": {"1": "90"}}))
    _refused(db, add(weight_hit_ratio=None))
    _refused(db, add(tier_points=None))
    _refused(db, add(structure=3))
    _refused(db, add(components=STRUCTURE_2["components"]))
    _refused(db, add(tier_values=STRUCTURE_2["tier_values"]))
    _refused(db, add(tier_points=JSON.NULL))
    _refused(db, add(tier_points=["90"]))
    _refused(db, add(**{**STRUCTURE_2, "components": JSON.NULL}))
    _refused(db, add(**{**STRUCTURE_2, "components": {"flags": "100"}}))
    _refused(db, add(**{**STRUCTURE_2, "tier_values": JSON.NULL}))
    _refused(db, add(**{**STRUCTURE_2, "tier_values": ["3", "2", "1"]}))


def test_settings_of_reads_a_row_of_either_structure(db: Session) -> None:
    version = _settings_version(db)
    row = _settings(version, **STRUCTURE_2)
    db.add(row)
    db.flush()
    read = score_settings.Settings.of(version, row)
    assert (read.structure, read.scorable, read.weight_appetite) == (2, True, None)
    assert [(c.key, c.on, c.weight) for c in read.components] == [
        (ScoreComponent.FLAGS, True, Decimal(100))
    ]
    assert read.tier_values == {"preferred": 3, "considered": 2, "undesirable": 1}
    earlier = score_settings.Settings.of(version, _settings(version))
    assert (earlier.structure, earlier.scorable) == (1, False)
    assert earlier.weight_appetite == Decimal(50)
    assert earlier.components == () and earlier.tier_values == {}


def test_a_score_holds_the_tier_words_of_its_structure(db: Session) -> None:
    score = _current_score(db)
    assert score.structure == 2

    def holds(structure: int, tier: Tier) -> Callable[[], None]:
        def change() -> None:
            score.structure = structure
            score.tier = tier

        return change

    for tier in EARLIER_TIERS:
        _accepted(db, holds(1, tier))
    for tier in (*NEW_TIERS, Tier.NONE):
        _accepted(db, holds(2, tier))
    for tier in NEW_TIERS:
        _refused(db, holds(1, tier))
    for tier in (Tier.ATTRACTIVE, Tier.CAUTION, Tier.ADVERSE):
        _refused(db, holds(2, tier))
    _refused(db, holds(3, Tier.NONE))


def test_a_rule_may_hold_consider_and_na(db: Session) -> None:
    rule = db.scalars(select(Rule).where(Rule.outcome == RuleOutcome.COMMENT).limit(1)).one()

    def gives(outcome: RuleOutcome) -> Callable[[], None]:
        return lambda: setattr(rule, "outcome", outcome)

    _accepted(db, gives(RuleOutcome.CONSIDER))
    _accepted(db, gives(RuleOutcome.NA))


def test_a_spotted_flag_is_red_unless_given_green(db: Session) -> None:
    flagged = db.execute(
        text(
            "INSERT INTO spotted_flag (id, organisation_id, submission_id, version_id,"
            " passage_id, document_id, quote, evidence, statement, model, prompt_version,"
            " status, is_current)"
            " SELECT gen_random_uuid(), d.organisation_id, d.submission_id, p.version_id, p.id,"
            " d.id, 'a quote', 'verified', 'a statement', 'test', 'test', 'recorded', false"
            " FROM document d, guide_passage p WHERE d.submission_id IS NOT NULL"
            " ORDER BY d.id, p.id LIMIT 1 RETURNING id, colour"
        )
    ).one()
    assert flagged.colour == FlagColour.RED.value
    _accepted(
        db,
        lambda: db.execute(
            text("UPDATE spotted_flag SET colour = 'green' WHERE id = :id"), {"id": flagged.id}
        ),
    )
    _refused(
        db,
        lambda: db.execute(
            text("UPDATE spotted_flag SET colour = 'amber' WHERE id = :id"), {"id": flagged.id}
        ),
    )


# -- the words -------------------------------------------------------------------------


def test_every_tier_has_its_word_wherever_one_is_looked_up() -> None:
    for tier in Tier:
        assert views.TIER_LABELS[tier], tier
        assert memo.TIER_WORDS[tier.value], tier
    for tier, word in GUIDE_WORDS.items():
        assert views.TIER_LABELS[tier] == word
        assert memo.TIER_WORDS[tier.value] == word


def test_every_rule_outcome_has_its_word_wherever_one_is_looked_up() -> None:
    for outcome in RuleOutcome:
        assert OUTCOME_WORDS[outcome], outcome
        for subject in (RuleSubject.SUBMISSION, RuleSubject.LINE):
            assert outcome_label(outcome, subject)
        if outcome != RuleOutcome.RECOMMEND:
            assert tiers.worst([tiers.of_outcome(outcome)]) in Tier
    assert OUTCOME_WORDS[RuleOutcome.CONSIDER] == "Considered"
    assert OUTCOME_WORDS[RuleOutcome.NA] == "N/A"


def test_the_portfolio_lists_an_earlier_tier_only_while_a_score_holds_it(db: Session) -> None:
    org = _org(db)
    guide = [*(t.value for t in tiers.ORDER), "not_triaged"]
    assert [c.key for c in views.overview(db, org, filters.PortfolioFilters()).by_tier] == guide
    score = _current_score(db)
    score.structure, score.tier = 1, Tier.ATTRACTIVE
    db.flush()
    by_tier = views.overview(db, org, filters.PortfolioFilters()).by_tier
    held = [*(t.value for t in tiers.ORDER), "attractive", "not_triaged"]
    assert [c.key for c in by_tier] == held
    assert [(c.label, c.count) for c in by_tier if c.key == "attractive"] == [("Attractive", 1)]
    assert by_tier[0].label == "Preferred" and by_tier[4].label == "Unknown"
    months = views.months(db, org, filters.PortfolioFilters())
    assert months and {tuple(c.key for c in m.by_tier) for m in months} == {tuple(held)}


# -- the seeded book -------------------------------------------------------------------


def test_the_seed_writes_structure_2_and_the_appetite_guides_tiers(db: Session) -> None:
    assert db.scalar(select(func.count()).select_from(Score).where(Score.structure != 2)) == 0
    assert (
        db.scalar(
            select(func.count()).select_from(ScoreSettings).where(ScoreSettings.structure != 2)
        )
        == 0
    )
    earlier = (Tier.ATTRACTIVE, Tier.CAUTION, Tier.ADVERSE)
    assert db.scalar(select(func.count()).select_from(Score).where(Score.tier.in_(earlier))) == 0
    assert db.scalar(select(func.count()).select_from(Score).where(Score.tier.in_(NEW_TIERS)))
    assert db.scalar(
        select(func.count())
        .select_from(Rule)
        .where(Rule.outcome.in_((RuleOutcome.CONSIDER, RuleOutcome.NA)))
    )
