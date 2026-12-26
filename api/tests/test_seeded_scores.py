"""The scores of the seeded book, held to the results in `fixtures/seeded-scores.json`: the
state, tier and score of every generated submission and, for a sample, each line's tier and
weight, the components and the reasons in order.

Every submission is scored again here through `run.score_submission`, under the versions
`run.rescore` reads. What the seed stored is not compared: a stored score may have been
worked out on the day the seed ran. Two dates are fixed instead:

- The scores are worked out as of two days before the book's own day. The outcomes the
  seed's hand-offs record fall one day later, on files that depend on when the seed runs, so
  the history counted is the generated closed history alone.
- The clock says a day years ahead. A date read from it would leave no history to count,
  and the results would differ.

Nothing here rewrites the recorded results. A difference names the submission and the
field, and what was found is written to a temporary file in the same layout. A person
compares the two and copies what is right.

Ids, notes, and the times a document was read and a score was worked out differ on every
seed and are left out. A reason keeps the kind of thing it links to, without its id.
"""

from __future__ import annotations

import copy
import io
import json
import uuid
from collections.abc import Callable
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from app import approval, clock
from app.enums import (
    ConfigKind,
    Decision,
    EvaluationTrigger,
    Evidence,
    FlagColour,
    OutcomeSource,
    RoleKey,
    ScoreComponent,
    ScoreState,
)
from app.guide import playbook, spotting, upload
from app.llm import Reply
from app.models import Outcome, Score, SpottedFlag, Submission, User
from app.rules import versions
from app.rules.loader import current_version
from app.triage import bind_model, hit_ratio, run
from app.triage.settings import Settings
from openpyxl import load_workbook
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session
from uw_synth import Dataset
from uw_synth.inputs import PLAYBOOK, PLAYBOOK_FLAGS

Results = dict[str, Any]
Scoring = Callable[..., Score]
Person = Callable[[RoleKey], User]

RECORDED = Path(__file__).parent / "fixtures" / "seeded-scores.json"
SCORED_AS_OF = date(2026, 11, 14)
CLOCK_SAYS = date(2031, 1, 1)
# The approved settings count the flags alone. The sample counts the broker's history too,
# so that both components, and what stands in for a short history, reach a score.
SAMPLE_WEIGHTS = {ScoreComponent.FLAGS: Decimal(60), ScoreComponent.HIT_RATIO: Decimal(40)}

LINE = ("line", "tier", "value", "weight", "left_out", "decline_suggested")
COMPONENT = (
    "key",
    "on",
    "weight",
    "value",
    "counts_as",
    "counts_as_50_because",
    "why_not_worked_out",
)


# -- what is compared ------------------------------------------------------------------------


def in_brief(score: Score) -> Results:
    """The state, tier and score, the number as its text."""
    return {
        "state": str(score.state),
        "tier": str(score.tier),
        "score": None if score.value is None else str(score.value),
    }


def in_full(score: Score) -> Results:
    """The brief result with the readings behind it."""
    factors = score.factors
    average = factors["tier"]
    return in_brief(score) | {
        "average": {key: average[key] for key in ("value", "weighted", "why_not_weighted")},
        "missing": [missing["label"] for missing in factors["missing"]],
        "lines": [
            {key: line[key] for key in LINE} | {"rules": [rule["name"] for rule in line["rules"]]}
            for line in factors["lines"]
        ],
        "components": [
            {key: component[key] for key in COMPONENT} for component in factors["components"]
        ],
        "reasons": [
            {
                "text": reason["text"],
                "helps": reason["helps"],
                "factor": reason["factor"],
                "link": reason["link"].partition(":")[0],
            }
            for reason in factors["reasons"]
        ],
    }


def changes(found: Any, recorded: Any, where: str = "") -> list[str]:
    """Each value that is not as recorded: where it stands, what was recorded and what was
    found. A place only one side has is `absent` on the other."""
    if isinstance(found, dict) and isinstance(recorded, dict):
        places = [
            (str(key), found.get(key, "absent"), recorded.get(key, "absent"))
            for key in [*recorded, *(key for key in found if key not in recorded)]
        ]
    elif isinstance(found, list) and isinstance(recorded, list):
        places = [
            (
                str(place + 1),
                found[place] if place < len(found) else "absent",
                recorded[place] if place < len(recorded) else "absent",
            )
            for place in range(max(len(found), len(recorded)))
        ]
    elif found == recorded:
        return []
    else:
        return [f"{where}: recorded {recorded!r}, found {found!r}"]
    return [
        change
        for name, one, other in places
        for change in changes(one, other, f"{where} {name}".strip())
    ]


def laid_out(value: Any, margin: str = "") -> str:
    """The results as JSON, each line of business, component and reason on a line of its
    own, so that one changed reading is one changed line."""
    inner = list(value.values()) if isinstance(value, dict) else value
    if not isinstance(inner, list) or not any(_holds_a_table(one) for one in inner):
        return json.dumps(value)
    deeper = margin + " "
    if isinstance(value, dict):
        opening, closing = "{", "}"
        rows = [f"{json.dumps(key)}: {laid_out(one, deeper)}" for key, one in value.items()]
    else:
        opening, closing = "[", "]"
        rows = [laid_out(one, deeper) for one in value]
    return f"{opening}\n{deeper}" + f",\n{deeper}".join(rows) + f"\n{margin}{closing}"


def _holds_a_table(value: Any) -> bool:
    return isinstance(value, dict) or (
        isinstance(value, list) and any(isinstance(one, dict) for one in value)
    )


def check(found: Results, recorded: Results, part: str, folder: Path) -> None:
    """Fail when `found` is not the `part` that was recorded, naming what differs and the
    file that holds what was found."""
    changed = changes(found, recorded[part])
    if not changed:
        return
    kept = folder / RECORDED.name
    kept.write_text(laid_out(recorded | {part: found}) + "\n")
    pytest.fail(
        "\n".join(
            [
                f"{len(changed)} values are not as recorded in {RECORDED.name} ({part}):",
                *changed[:20],
                f"What was found is in {kept}. Compare the two and copy only what is right.",
            ]
        )
    )


# -- scoring ---------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def recorded() -> Results:
    results: Results = json.loads(RECORDED.read_text())
    return results


def with_the_hit_ratio(approved: Settings) -> Settings:
    """The approved settings with the hit ratio ticked as well. Held in memory only."""
    return replace(
        approved,
        components=tuple(
            replace(
                component,
                on=component.key in SAMPLE_WEIGHTS,
                weight=SAMPLE_WEIGHTS.get(component.key, Decimal(0)),
            )
            for component in approved.components
        ),
    )


@pytest.fixture
def scored(db: Session, monkeypatch: pytest.MonkeyPatch) -> Scoring:
    """Scores a submission by its reference, as `run.rescore` would under the approved
    settings, or under them with the hit ratio ticked."""
    monkeypatch.setattr(clock, "real_today", lambda *_: CLOCK_SAYS)

    def score(reference: str, *, count_hit_ratio: bool = False) -> Score:
        submission = db.scalars(select(Submission).where(Submission.reference == reference)).one()
        organisation = submission.organisation_id
        appetite, approved = run.current_versions(db, organisation)
        return run.score_submission(
            db,
            submission,
            trigger=EvaluationTrigger.RESCORE,
            appetite=appetite,
            settings=with_the_hit_ratio(approved) if count_hit_ratio else approved,
            as_of=SCORED_AS_OF,
            playbook=current_version(db, organisation, ConfigKind.PLAYBOOK),
            bind_model=bind_model.current(db, organisation),
        )

    return score


def _references(db: Session, dataset: Dataset) -> list[str]:
    generated = [submission.id for submission in dataset.submissions]
    return list(
        db.scalars(
            select(Submission.reference)
            .where(Submission.id.in_(generated))
            .order_by(Submission.reference)
        )
    )


# -- the recorded results --------------------------------------------------------------------


def test_every_generated_submission_is_scored_as_recorded(
    db: Session, dataset: Dataset, scored: Scoring, recorded: Results, tmp_path: Path
) -> None:
    found = {reference: in_brief(scored(reference)) for reference in _references(db, dataset)}
    assert len(found) == len(dataset.submissions)
    check(found, recorded, "every_submission", tmp_path)


def test_the_sample_is_scored_as_recorded_in_full(
    scored: Scoring, recorded: Results, tmp_path: Path
) -> None:
    found = {
        reference: in_full(scored(reference, count_hit_ratio=True))
        for reference in recorded["sample"]
    }
    check(found, recorded, "sample", tmp_path)


def test_the_sample_covers_each_case_a_score_can_take(recorded: Results) -> None:
    every, sample = recorded["every_submission"].values(), recorded["sample"].values()
    assert {one["state"] for one in sample} == {state.value for state in ScoreState}
    assert {one["tier"] for one in sample} == {one["tier"] for one in every}
    assert any(one["missing"] for one in sample)
    assert {one["average"]["weighted"] for one in sample} == {True, False}
    history = [
        component
        for one in sample
        for component in one["components"]
        if component["key"] == ScoreComponent.HIT_RATIO
    ]
    assert any(component["value"] is not None for component in history)
    assert any(component["counts_as_50_because"] for component in history)
    # The seeded playbook looks for bad signs only, so the green flag has a case of its own.
    for part, flag in (("sample", "Red flag: "), ("green_flag", "Green flag: ")):
        texts = [r["text"] for one in recorded[part].values() for r in one["reasons"]]
        assert any(text.startswith(flag) for text in texts), f"{part} holds no {flag.lower()}"


def test_only_the_closed_history_is_counted(db: Session) -> None:
    since, until = hit_ratio.window(SCORED_AS_OF)
    sources = db.scalars(
        select(Outcome.source).where(Outcome.occurred_on.between(since, until))
    ).all()
    assert sources
    assert set(sources) == {OutcomeSource.SYNTHETIC_HISTORY}


def test_no_sampled_file_holds_two_document_flags(db: Session, recorded: Results) -> None:
    """Two written at one moment would be ordered by their random ids, and so would their
    reasons."""
    held = db.execute(
        select(Submission.reference, func.count())
        .join(SpottedFlag, SpottedFlag.submission_id == Submission.id)
        .where(Submission.reference.in_(recorded["sample"]))
        .group_by(Submission.reference)
    ).all()
    assert [reference for reference, count in held if count > 1] == []


def test_scoring_twice_gives_the_same_result(scored: Scoring, recorded: Results) -> None:
    for reference in recorded["sample"]:
        first = in_full(scored(reference, count_hit_ratio=True))
        assert changes(in_full(scored(reference, count_hit_ratio=True)), first, reference) == []


# -- a green flag ----------------------------------------------------------------------------

# The passage read for habitational general liability, and the words of a loss run that
# answer it once it looks for a good sign.
PASSAGE = "Synthetic Playbook!D23"
GOOD_SIGN = "A policy period with no claims reported."
WORDS = "No claims reported for this period"
STATEMENT = "The loss runs show a policy period with no claims"


def _flags_with_a_good_sign() -> bytes:
    """The seeded playbook's flags, with one passage looking for a good sign."""
    book = load_workbook(PLAYBOOK_FLAGS)
    header, *rows = book["Look for"].iter_rows()
    column = {cell.value: place for place, cell in enumerate(header)}
    row = next(row for row in rows if row[column["Passage"]].value == PASSAGE)
    row[column["Text"]].value = GOOD_SIGN
    row[column["Colour"]].value = FlagColour.GREEN.value
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


class FindsTheGoodSign:
    """Stands in for the model: answers the good sign's question from the first document."""

    model = "stand-in"

    def structured(self, *, parts: list[Any], **_: Any) -> Reply:
        asked = next(line for line in parts[0].text.splitlines() if line.endswith(GOOD_SIGN))
        found = {
            "look_for": asked.partition(":")[0],
            "source": "D1",
            "page": 1,
            "quote": WORDS,
            "statement": STATEMENT,
        }
        return Reply(data={"found": [found]}, model=self.model)


def _flags_held(db: Session, submission_id: uuid.UUID) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(SpottedFlag)
            .where(SpottedFlag.submission_id == submission_id)
        )
        or 0
    )


def test_a_green_document_flag_adds_its_points_and_its_reason_alone(
    db: Session,
    engine: Engine,
    person: Person,
    scored: Scoring,
    recorded: Results,
    tmp_path: Path,
) -> None:
    """The one case the seeded book cannot show. A next playbook, approved by the two
    people it takes, looks for a good sign; the reader finds it on the file's loss run; and
    the same file, scored before and after, differs by that flag. All of it is rolled back."""
    (reference,) = recorded["green_flag"]
    submission = db.scalars(select(Submission).where(Submission.reference == reference)).one()
    before, before_approved = in_full(scored(reference, count_hit_ratio=True)), scored(reference)
    check({**recorded["sample"], reference: before}, recorded, "sample", tmp_path)
    assert _flags_held(db, submission.id) == 0

    added = db.begin_nested()
    owner = person(RoleKey.CONFIGURATION_OWNER)
    version = upload.upload(
        db, owner, PLAYBOOK.name, None, PLAYBOOK.read_bytes(), ConfigKind.PLAYBOOK
    )
    playbook.load_expected(db, owner, version, _flags_with_a_good_sign(), PLAYBOOK_FLAGS.name)
    versions.decide_all(db, owner, version, Decision.CONFIRMED)
    submitted = approval.submit(db, owner, version, "A claim-free period counts for a file")
    approver = person(RoleKey.CONFIGURATION_APPROVER)
    approval.approve(db, approver, version, expected_round=submitted.round)
    reading = spotting.read(db, submission, client=FindsTheGoodSign())
    assert reading is not None and (reading.kept, reading.not_found) == (1, 0)
    flag = db.scalars(select(SpottedFlag).where(SpottedFlag.submission_id == submission.id)).one()
    assert (flag.colour, flag.evidence) == (FlagColour.GREEN, Evidence.VERIFIED)

    after, after_approved = in_full(scored(reference, count_hit_ratio=True)), scored(reference)
    check({reference: after}, recorded, "green_flag", tmp_path)
    # Ten points on the flag score: all of them in the approved score, 60% in the sample's.
    assert before_approved.value is not None and after_approved.value is not None
    assert after_approved.value - before_approved.value == Decimal(10)
    assert Decimal(after["score"]) - Decimal(before["score"]) == Decimal(6)
    # Its reason leads. The others are the same ones, the broker's still in third place.
    leading, *others = after["reasons"]
    assert leading["text"].startswith("Green flag: ") and leading["helps"] is True
    assert sorted(others, key=str) == sorted(before["reasons"], key=str)
    assert before["reasons"][2] == after["reasons"][2]
    moved = changes(after | {"reasons": []}, before | {"reasons": []})
    assert [change.partition(":")[0] for change in moved] == [
        "score",
        "components 1 value",
        "components 1 counts_as",
    ]

    with Session(engine) as elsewhere:
        assert _flags_held(elsewhere, submission.id) == 0
    added.rollback()
    assert _flags_held(db, submission.id) == 0
    assert changes(in_full(scored(reference, count_hit_ratio=True)), before) == []


# -- a difference is seen --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("part", "field"), [("every_submission", "score"), ("sample", "reasons 1 text")]
)
def test_one_changed_value_is_named_with_its_submission(
    recorded: Results, tmp_path: Path, part: str, field: str
) -> None:
    found = recorded[part]
    reference = next(one for one in found if found[one]["score"] is not None)
    changed = copy.deepcopy(recorded)
    *steps, last = field.split()
    held = changed[part][reference]
    for step in steps:
        held = held[int(step) - 1] if step.isdigit() else held[step]
    was, held[last] = held[last], f"{held[last]}1"
    with pytest.raises(pytest.fail.Exception) as failure:
        check(found, changed, part, tmp_path)
    assert f"{reference} {field}: recorded {held[last]!r}, found {was!r}" in str(failure.value)
    assert json.loads((tmp_path / RECORDED.name).read_text()) == recorded
