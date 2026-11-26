"""The records of the appetite tier, the score and winnability (depth contract 20.2):
migration 0033, its constraints, the widened vocabularies and their words, and the seeded
book scoring as it did."""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from app.enums import (
    ConfigKind,
    FactSource,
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
    Fact,
    GuideNote,
    Organisation,
    Rule,
    Score,
    ScoreSettings,
    Submission,
    User,
)
from app.portfolio import filters, views
from app.rules.wording import OUTCOME_WORDS, outcome_label
from app.seed import _alembic_config
from app.triage import memo
from app.triage import score as scoring
from sqlalchemy import Engine, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

SEEDED_SCORES = Path(__file__).parent / "fixtures" / "seeded_scores_structure_1.json"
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


def _fact(db: Session, **given: Any) -> Fact:
    submission = db.scalars(select(Submission).order_by(Submission.reference).limit(1)).one()
    user = db.scalars(select(User).order_by(User.email).limit(1)).one()
    values: dict[str, Any] = {
        "organisation_id": submission.organisation_id,
        "submission_id": submission.id,
        "subject_type": "submission",
        "subject_id": submission.id,
        "field": "effective_date",
        "value": "2027-01-01",
        "source_type": FactSource.USER,
        "source_user_id": user.id,
        "confidence": Decimal(1),
    }
    values.update(given)
    return Fact(**values)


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


_COUNTED = ("score", "score_settings", "spotted_flag", "guide_note", "fact", "rule")


def test_0033_goes_down_and_up_on_the_seeded_book_and_its_rows_keep_their_meaning(
    engine: Engine,
) -> None:
    """Every row there is takes structure 1, red and not estimated; the way down drops the
    columns and the new words and keeps every row, so nothing needs putting back."""
    config = _alembic_config()
    before = {table: _scalar(engine, f"SELECT count(*) FROM {table}") for table in _COUNTED}
    assert all(before[t] for t in ("score", "score_settings", "guide_note", "fact", "rule"))
    try:
        command.downgrade(config, "0032")
        for table, column in (
            ("score", "structure"),
            ("score_settings", "structure"),
            ("score_settings", "components"),
            ("score_settings", "tier_values"),
            ("spotted_flag", "colour"),
            ("guide_note", "colour"),
            ("fact", "estimated"),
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
    finally:
        command.upgrade(config, "head")
    after = {table: _scalar(engine, f"SELECT count(*) FROM {table}") for table in _COUNTED}
    assert after == before
    assert _scalar(engine, "SELECT count(*) FROM score WHERE structure <> 1") == 0
    assert _scalar(engine, "SELECT count(*) FROM score_settings WHERE structure <> 1") == 0
    assert _scalar(engine, "SELECT count(*) FROM spotted_flag WHERE colour <> 'red'") == 0
    assert _scalar(engine, "SELECT count(*) FROM guide_note WHERE colour IS NOT NULL") == 0
    assert _scalar(engine, "SELECT count(*) FROM fact WHERE estimated") == 0


@pytest.fixture
def held_rows(engine: Engine) -> Iterator[None]:
    """One committed row of each kind 0032 cannot hold, taken back after the test."""
    with engine.begin() as c:
        rule = c.execute(
            text("SELECT id FROM rule WHERE outcome = 'comment' ORDER BY id LIMIT 1")
        ).scalar_one()
        score, tier = c.execute(
            text("SELECT id, tier FROM score WHERE is_current ORDER BY id LIMIT 1")
        ).one()
        replayed, replayed_tier = c.execute(
            text("SELECT id, tier FROM replay_result ORDER BY id LIMIT 1")
        ).one()
        note = c.execute(
            text("SELECT id FROM guide_note WHERE kind = 'look_for' ORDER BY id LIMIT 1")
        ).scalar_one()
    added: dict[str, Any] = {}
    try:
        with Session(engine) as db:
            version = _settings_version(db)
            db.add(_settings(version, **STRUCTURE_2))
            estimate = _fact(db, estimated=True)
            db.add(estimate)
            db.flush()
            added = {"version": version.id, "fact": estimate.id}
            db.commit()
        with engine.begin() as c:
            c.execute(text("UPDATE rule SET outcome = 'consider' WHERE id = :id"), {"id": rule})
            c.execute(
                text("UPDATE score SET structure = 2, tier = 'preferred' WHERE id = :id"),
                {"id": score},
            )
            c.execute(text("UPDATE replay_result SET tier = 'na' WHERE id = :id"), {"id": replayed})
            c.execute(text("UPDATE guide_note SET colour = 'green' WHERE id = :id"), {"id": note})
            added["flag"] = c.execute(
                text(
                    "INSERT INTO spotted_flag (id, organisation_id, submission_id, version_id,"
                    " passage_id, document_id, quote, evidence, statement, model,"
                    " prompt_version, status, is_current, colour)"
                    " SELECT gen_random_uuid(), d.organisation_id, d.submission_id,"
                    " p.version_id, p.id, d.id, 'a quote', 'verified', 'a statement', 'test',"
                    " 'test', 'recorded', false, 'green'"
                    " FROM document d, guide_passage p"
                    " WHERE d.submission_id IS NOT NULL ORDER BY d.id, p.id LIMIT 1"
                    " RETURNING id"
                )
            ).scalar_one()
        yield
    finally:
        with engine.begin() as c:
            c.execute(text("UPDATE rule SET outcome = 'comment' WHERE id = :id"), {"id": rule})
            c.execute(
                text("UPDATE score SET tier = :tier, structure = 1 WHERE id = :id"),
                {"id": score, "tier": tier},
            )
            c.execute(
                text("UPDATE replay_result SET tier = :tier WHERE id = :id"),
                {"id": replayed, "tier": replayed_tier},
            )
            c.execute(text("UPDATE guide_note SET colour = NULL WHERE id = :id"), {"id": note})
            if "flag" in added:
                c.execute(text("DELETE FROM spotted_flag WHERE id = :id"), {"id": added["flag"]})
            if "fact" in added:
                c.execute(text("DELETE FROM fact WHERE id = :id"), {"id": added["fact"]})
            if "version" in added:
                c.execute(
                    text("DELETE FROM config_version WHERE id = :id"), {"id": added["version"]}
                )


@pytest.mark.usefixtures("held_rows")
def test_the_way_down_is_refused_while_a_row_holds_a_new_word_and_names_the_count(
    engine: Engine,
) -> None:
    config = _alembic_config()
    try:
        with pytest.raises(RuntimeError) as refused:
            command.downgrade(config, "0032")
    finally:
        command.upgrade(config, "head")
    message = str(refused.value)
    for held in (
        "1 with rule.outcome consider or na",
        "1 with score.tier of the appetite guide",
        "1 with replay_result.tier of the appetite guide",
        "1 with score.structure 2",
        "1 with score_settings.structure 2",
        "1 with spotted_flag.colour green",
        "1 with guide_note.colour green",
        "1 with fact.estimated",
    ):
        assert held in message, message
    assert _column_exists(engine, "fact", "estimated")
    assert _scalar(engine, "SELECT count(*) FROM rule WHERE outcome = 'consider'") == 1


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


def test_only_a_person_s_value_is_an_estimate(db: Session) -> None:
    _accepted(db, lambda: db.add(_fact(db, estimated=True)))
    _refused(
        db,
        lambda: db.add(
            _fact(
                db,
                estimated=True,
                source_type=FactSource.PROVIDER,
                source_user_id=None,
                provider="test",
            )
        ),
    )
    plain = _fact(db, source_type=FactSource.PROVIDER, source_user_id=None, provider="test")
    db.add(plain)
    db.flush()
    assert plain.estimated is False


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


def test_a_score_holds_the_tier_words_of_its_structure(db: Session) -> None:
    score = _current_score(db)
    assert score.structure == 1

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
            assert scoring._TIER_RANK[scoring._OUTCOME_TIER[outcome]] is not None
    assert OUTCOME_WORDS[RuleOutcome.CONSIDER] == "Considered"
    assert OUTCOME_WORDS[RuleOutcome.NA] == "N/A"


def test_the_portfolio_lists_an_appetite_guide_tier_only_once_a_score_holds_it(
    db: Session,
) -> None:
    org = _org(db)
    earlier = [*(t.value for t in EARLIER_TIERS), "not_triaged"]
    assert [c.key for c in views.overview(db, org, filters.PortfolioFilters()).by_tier] == earlier
    score = _current_score(db)
    score.structure, score.tier = 2, Tier.PREFERRED
    db.flush()
    by_tier = views.overview(db, org, filters.PortfolioFilters()).by_tier
    assert [c.key for c in by_tier] == ["preferred", *earlier]
    assert by_tier[0].label == "Preferred" and by_tier[0].count == 1
    months = views.months(db, org, filters.PortfolioFilters())
    assert months and {tuple(c.key for c in m.by_tier) for m in months} == {("preferred", *earlier)}


# -- the seeded book -------------------------------------------------------------------


def test_the_seed_writes_structure_1_and_the_earlier_tier_words(db: Session) -> None:
    assert db.scalar(select(func.count()).select_from(Score).where(Score.structure != 1)) == 0
    assert (
        db.scalar(
            select(func.count()).select_from(ScoreSettings).where(ScoreSettings.structure != 1)
        )
        == 0
    )
    assert db.scalar(select(func.count()).select_from(Score).where(Score.tier.in_(NEW_TIERS))) == 0
    assert (
        db.scalar(
            select(func.count())
            .select_from(Rule)
            .where(Rule.outcome.in_((RuleOutcome.CONSIDER, RuleOutcome.NA)))
        )
        == 0
    )


def test_the_seeded_book_scores_as_it_did(db: Session) -> None:
    """The current score of every seeded submission, as the code before structure 2 worked
    it out on this dataset (`conftest.AS_OF`, 50 submissions). The seed writes structure 1,
    so nothing here may move until the seed writes structure 2."""
    expected = json.loads(SEEDED_SCORES.read_text())
    found = {
        reference: [str(state), str(tier), None if value is None else str(value)]
        for reference, state, tier, value in db.execute(
            select(Submission.reference, Score.state, Score.tier, Score.value)
            .join(Score, Score.submission_id == Submission.id)
            .where(Score.is_current)
        )
    }
    assert found == expected
