"""The records of the appetite tier, the score and winnability (depth contract 20.2):
migration 0033, its constraints, the widened vocabularies and their words, and the seeded
book scoring as it did."""

from __future__ import annotations

import json
import random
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
    Insured,
    Organisation,
    Rule,
    Score,
    ScoreSettings,
    Submission,
    User,
)
from app.portfolio import filters, views
from app.risk import summary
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


def _write_one_of_each_new_kind(engine: Engine, written: dict[str, Any]) -> None:
    """New rows of every kind 0032 cannot hold, and two seeded notes turned into a
    Considered and an N/A rule, each recorded in `written` as soon as it is there."""
    with engine.begin() as c:
        notes = c.execute(
            text("SELECT id, message FROM rule WHERE outcome = 'comment' ORDER BY id LIMIT 2")
        ).all()
        written["rules"] = {row.id: row.message for row in notes}
        for (rule, _), outcome in zip(notes, ("consider", "na"), strict=True):
            c.execute(
                text("UPDATE rule SET outcome = :o WHERE id = :id"), {"o": outcome, "id": rule}
            )
    with Session(engine) as db:
        version = _settings_version(db)
        db.add(_settings(version, **STRUCTURE_2))
        estimate = _fact(db, estimated=True)
        db.add(estimate)
        db.flush()
        written["settings"], written["fact"] = version.id, estimate.id
        db.commit()
    with engine.begin() as c:

        def one(sql: str, **params: Any) -> Any:
            return c.execute(text(sql), params).one()

        written["approval"] = one(
            "INSERT INTO approval (id, organisation_id, version_id, round, submitted_by_user_id,"
            " submitted_at, decision)"
            " SELECT gen_random_uuid(), v.organisation_id, v.id, 1, u.id, now(), 'pending'"
            " FROM config_version v, app_user u WHERE v.id = :v ORDER BY u.email LIMIT 1"
            " RETURNING id",
            v=written["settings"],
        )[0]
        written["score"] = one(
            "INSERT INTO score (id, organisation_id, submission_id, evaluation_id,"
            " settings_version_id, state, value, tier, factors, is_current, structure)"
            " SELECT gen_random_uuid(), organisation_id, submission_id, evaluation_id,"
            " :v, 'scored', 50, 'preferred', '{}', false, 2"
            " FROM score WHERE is_current ORDER BY id LIMIT 1 RETURNING id",
            v=written["settings"],
        )[0]
        written["feedback"] = one(
            "INSERT INTO feedback (id, organisation_id, user_id, subject_type, subject_id,"
            " verdict, created_at, updated_at)"
            " SELECT gen_random_uuid(), s.organisation_id, u.id, 'score', s.id, 'up', now(),"
            " now() FROM score s, app_user u WHERE s.id = :s ORDER BY u.email LIMIT 1"
            " RETURNING id",
            s=written["score"],
        )[0]
        written["replay_run"] = one(
            "INSERT INTO replay_run (id, organisation_id, versions, scope, status, counts)"
            " SELECT gen_random_uuid(), organisation_id, '{}', scope, status, '{}'"
            " FROM replay_run ORDER BY id LIMIT 1 RETURNING id"
        )[0]
        written["replay_result"] = one(
            "INSERT INTO replay_result (id, organisation_id, run_id, submission_id, state, value,"
            " tier, factors)"
            " SELECT gen_random_uuid(), organisation_id, :r, submission_id, 'scored', 50, 'na',"
            " '{}' FROM score WHERE is_current ORDER BY id LIMIT 1 RETURNING id",
            r=written["replay_run"],
        )[0]
        written["flag"] = one(
            "INSERT INTO spotted_flag (id, organisation_id, submission_id, version_id,"
            " passage_id, document_id, quote, evidence, statement, model, prompt_version,"
            " status, is_current, colour)"
            " SELECT gen_random_uuid(), d.organisation_id, d.submission_id, p.version_id, p.id,"
            " d.id, 'a quote', 'verified', 'a statement', 'test', 'test', 'recorded', false,"
            " 'green' FROM document d, guide_passage p WHERE d.submission_id IS NOT NULL"
            " ORDER BY d.id, p.id LIMIT 1 RETURNING id"
        )[0]
        written["note"] = one(
            "INSERT INTO guide_note (id, organisation_id, version_id, passage_id, text, origin,"
            " decision, kind, colour)"
            " SELECT gen_random_uuid(), organisation_id, version_id, passage_id, text, origin,"
            " decision, kind, 'green' FROM guide_note WHERE kind = 'look_for'"
            " ORDER BY id LIMIT 1 RETURNING id"
        )[0]
        written["green_rule"] = one(
            "INSERT INTO rule (id, organisation_id, version_id, passage_id, ordinal, name,"
            " rule_set, applies_to, line, conditions, outcome, message, origin, decision,"
            " edited, decided_by_user_id, decided_at)"
            " SELECT gen_random_uuid(), r.organisation_id, r.version_id, r.passage_id,"
            " r.ordinal + 1000, r.name, r.rule_set, r.applies_to, r.line, r.conditions,"
            " 'prefer', r.message, r.origin, r.decision, r.edited, r.decided_by_user_id,"
            " r.decided_at FROM rule r JOIN config_version v ON v.id = r.version_id"
            " WHERE v.kind = 'playbook' ORDER BY r.id LIMIT 1 RETURNING id"
        )[0]
        written["green_result"] = one(
            "INSERT INTO rule_result (id, organisation_id, evaluation_id, rule_id, result,"
            " subjects, missing_fields, facts_read)"
            " SELECT gen_random_uuid(), x.organisation_id, x.evaluation_id, :g, x.result,"
            " x.subjects, x.missing_fields, x.facts_read FROM rule_result x"
            " ORDER BY x.id LIMIT 1 RETURNING id",
            g=written["green_rule"],
        )[0]


_GONE = {
    "score": "score",
    "feedback": "feedback",
    "replay_result": "replay_result",
    "settings": "config_version",
    "approval": "approval",
    "flag": "spotted_flag",
    "note": "guide_note",
    "green_rule": "rule",
    "green_result": "rule_result",
}


def _take_back(engine: Engine, written: dict[str, Any]) -> None:
    with engine.begin() as c:
        for key, table in (
            ("feedback", "feedback"),
            ("score", "score"),
            ("approval", "approval"),
            ("settings", "config_version"),
            ("replay_run", "replay_run"),
            ("flag", "spotted_flag"),
            ("note", "guide_note"),
            ("green_result", "rule_result"),
            ("green_rule", "rule"),
            ("fact", "fact"),
        ):
            if key in written:
                c.execute(text(f"DELETE FROM {table} WHERE id = :id"), {"id": written[key]})
        for rule in written.get("rules", {}):
            c.execute(text("UPDATE rule SET outcome = 'comment' WHERE id = :id"), {"id": rule})


def test_0033_goes_down_with_rows_of_every_new_kind_and_up_again(engine: Engine) -> None:
    """What 0032 cannot hold goes on the way down; a Considered or N/A rule comes back as
    the note it was, with its message; the estimated mark goes with its column."""
    config = _alembic_config()
    written: dict[str, Any] = {}
    try:
        _write_one_of_each_new_kind(engine, written)
        command.downgrade(config, "0032")
        for key, table in _GONE.items():
            assert (
                _scalar(engine, f"SELECT count(*) FROM {table} WHERE id = '{written[key]}'") == 0
            ), key
        assert _scalar(engine, f"SELECT count(*) FROM fact WHERE id = '{written['fact']}'") == 1
        assert not _column_exists(engine, "fact", "estimated")
        with engine.connect() as c:
            rules: dict[Any, Any] = dict(
                c.execute(
                    text("SELECT id, outcome FROM rule WHERE id = ANY(:ids)"),
                    {"ids": list(written["rules"])},
                ).all()
            )
            messages: dict[Any, Any] = dict(
                c.execute(
                    text("SELECT id, message FROM rule WHERE id = ANY(:ids)"),
                    {"ids": list(written["rules"])},
                ).all()
            )
        assert set(rules.values()) == {"comment"}
        assert messages == written["rules"]
        command.upgrade(config, "head")
        fact = written["fact"]
        assert _scalar(engine, f"SELECT estimated FROM fact WHERE id = '{fact}'") is False
    finally:
        command.upgrade(config, "head")
        _take_back(engine, written)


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


# -- the summary's sources -------------------------------------------------------------


class _Rows:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return self._rows

    def __iter__(self) -> Iterator[Any]:
        return iter(self._rows)


def _sources(db: Session, submission: Submission) -> list[tuple[Any, ...]]:
    gathered = summary.gather(db, submission)
    return [
        (s.id, s.label, s.text, s.ref.get("subject_id"), s.ref.get("field"))
        for s in gathered.items.values()
    ]


def test_the_summary_s_sources_take_one_order_whatever_order_the_rows_come_in(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    submission = db.scalars(
        select(Submission)
        .join(Insured)
        .where(Insured.legal_name == "Yarrowdale Assurance Partners LLC")
    ).one()
    periods = db.scalar(
        select(func.count(func.distinct(Fact.subject_id))).where(
            Fact.submission_id == submission.id, Fact.subject_type == "exposure_period"
        )
    )
    assert periods is not None and periods >= 3
    first = _sources(db, submission)
    real = db.scalars

    def arranged(arrange: Callable[[list[Any]], list[Any]]) -> Callable[..., Any]:
        def scalars(statement: Any, *args: Any, **kwargs: Any) -> Any:
            result = real(statement, *args, **kwargs)
            described = getattr(statement, "column_descriptions", None) or [{}]
            if described[0].get("entity") is Fact:
                return _Rows(arrange(list(result.all())))
            return result

        return scalars

    shuffled = random.Random(20261126)
    for arrange in (
        lambda rows: rows[::-1],
        lambda rows: shuffled.sample(rows, len(rows)),
    ):
        monkeypatch.setattr(db, "scalars", arranged(arrange))
        assert _sources(db, submission) == first
    monkeypatch.setattr(db, "scalars", real)
    db.execute(text("UPDATE fact SET value = value WHERE submission_id = :s"), {"s": submission.id})
    db.expire_all()
    assert _sources(db, submission) == first
