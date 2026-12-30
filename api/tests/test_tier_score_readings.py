"""The three readings apart (depth contract section 20): the tier's average and its weights,
the score settings of structure 2 and their check, triage waiting on settings of the
earlier structure, a kept score shown as kept, the first replay of structure 2 against
kept scores, and the colour of a playbook "look for" from the configuration owner to the
flag it raises. The tiers, the flag score and the components from a table of cases are in
`test_score.py`."""

from __future__ import annotations

import io
import random
import uuid
from collections.abc import Callable, Iterator
from decimal import Decimal
from typing import Any, cast

import pytest
from app import approval
from app.enums import (
    ActorType,
    ConfigKind,
    Decision,
    FactSource,
    FlagColour,
    GuideNoteKind,
    PassageDisposition,
    PassageKind,
    ReplayScope,
    RoleKey,
    RuleOrigin,
    Stage,
    Tier,
    VersionOrigin,
    VersionStatus,
)
from app.extraction import fields as schema_fields
from app.guide import drafting, prompts, spotting
from app.guide.playbook import LookFor, Scope
from app.llm import Reply
from app.models import (
    ConfigVersion,
    Document,
    Fact,
    GuideNote,
    GuidePassage,
    Insured,
    ReplayResult,
    Score,
    ScoreSettings,
    SpottedFlag,
    Submission,
    User,
)
from app.rules.loader import LoadRefused, current_version, parse
from app.triage import replay, run, tiers
from app.triage import settings as score_settings
from app.triage.score import current_score
from app.triage.tiers import LineIn, Premium
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from uw_synth.inputs import PLAYBOOK_FLAGS

Person = Callable[[RoleKey], User]
SignIn = Callable[[str], dict[str, str]]
VALUES = dict(tiers.FIRST_VALUES)
GL, AUTO, EXCESS = "general_liability", "commercial_auto", "excess"


def _line(line: str, tier: Tier, amount: str | None = None, estimated: bool = False) -> LineIn:
    premium = Premium(Decimal(amount), "test", estimated) if amount is not None else None
    return LineIn(line, line.replace("_", " ").capitalize(), tier, premium)


# -- the weights (T6, T9) ----------------------------------------------------------------------


def test_the_average_weighs_each_line_by_its_premium_once_every_line_holds_one() -> None:
    found = tiers.average(
        [
            _line("general_liability", Tier.PREFERRED, "90000"),
            _line("commercial_auto", Tier.UNDESIRABLE, "10000"),
        ],
        VALUES,
    )
    # (3 x 90,000 + 1 x 10,000) / 100,000 = 2.8: Preferred, where the plain average is 2.
    assert (found.tier, found.value, found.weighted) == (Tier.PREFERRED, Decimal("2.8"), True)
    assert [x["weight"] for x in found.lines] == ["90000", "10000"]
    assert found.why_not_weighted is None
    assert "weighted by each line's expiring premium" in found.words()


@pytest.mark.parametrize(
    ("auto", "why"),
    [
        (None, "commercial auto has no expiring premium"),
        ("0", "the expiring premium of commercial auto is zero"),
        ("-500", "the expiring premium of commercial auto is below zero"),
    ],
)
def test_a_missing_zero_or_negative_premium_gives_the_plain_average_and_says_why(
    auto: str | None, why: str
) -> None:
    found = tiers.average(
        [
            _line("general_liability", Tier.PREFERRED, "90000"),
            _line("commercial_auto", Tier.UNDESIRABLE, auto),
        ],
        VALUES,
    )
    assert (found.tier, found.value, found.weighted) == (Tier.CONSIDERED, Decimal(2), False)
    assert found.why_not_weighted == why
    assert {x["weight"] for x in found.lines} == {"1"}
    assert why in found.words()


def test_no_premium_on_any_line_says_so() -> None:
    found = tiers.average(
        [_line("general_liability", Tier.PREFERRED), _line("excess", Tier.CONSIDERED)], VALUES
    )
    assert found.why_not_weighted == "no line has an expiring premium"


def test_an_estimate_weighs_as_a_reported_figure_and_is_counted() -> None:
    reported = tiers.average(
        [
            _line("general_liability", Tier.PREFERRED, "30000"),
            _line("excess", Tier.UNDESIRABLE, "10000"),
        ],
        VALUES,
    )
    estimated = tiers.average(
        [
            _line("general_liability", Tier.PREFERRED, "30000", estimated=True),
            _line("excess", Tier.UNDESIRABLE, "10000"),
        ],
        VALUES,
    )
    assert estimated.value == reported.value == Decimal("2.5")
    assert (estimated.estimates, reported.estimates) == (1, 0)
    assert estimated.words().endswith("1 of the weights is an estimate.")


def test_a_line_left_out_of_the_average_needs_no_premium_for_the_others_to_weigh() -> None:
    found = tiers.average(
        [
            _line("general_liability", Tier.PREFERRED, "30000"),
            _line("excess", Tier.CONSIDERED, "10000"),
            _line("property", Tier.NA),
            _line("commercial_auto", Tier.UNDESIRABLE),
        ],
        VALUES,
        dropped={"commercial_auto"},
    )
    assert found.weighted and found.value == Decimal("2.75")
    assert {x["line"]: x["why"] for x in found.left_out} == {
        "property": "N/A",
        "commercial_auto": "dropped",
    }


# -- the decline the lines suggest (T11) -------------------------------------------------------


@pytest.mark.parametrize(
    ("given", "dropped", "suggested"),
    [
        pytest.param([(GL, Tier.UNDESIRABLE), (AUTO, Tier.UNDESIRABLE)], (), True, id="every-line"),
        pytest.param([(GL, Tier.UNDESIRABLE), (EXCESS, Tier.NA)], (), True, id="na-left-out"),
        pytest.param(
            [(GL, Tier.UNDESIRABLE), (AUTO, Tier.CONSIDERED)], (AUTO,), True, id="dropped-left-out"
        ),
        pytest.param(
            [(GL, Tier.UNDESIRABLE), (AUTO, Tier.CONSIDERED)], (), False, id="one-not-undesirable"
        ),
        pytest.param([(GL, Tier.UNDESIRABLE), (AUTO, Tier.NONE)], (), False, id="unknown-counts"),
        pytest.param(
            [(GL, Tier.UNDESIRABLE), (AUTO, Tier.NONE), (EXCESS, Tier.NA)],
            (),
            False,
            id="unknown-counts-beside-na",
        ),
        pytest.param([], (), False, id="no-lines"),
        pytest.param([(GL, Tier.NA), (EXCESS, Tier.NA)], (), False, id="only-na"),
        pytest.param([(GL, Tier.UNDESIRABLE)], (GL,), False, id="only-dropped"),
        pytest.param(
            [(GL, Tier.UNDESIRABLE), (EXCESS, Tier.NA)], (GL,), False, id="dropped-and-na"
        ),
    ],
)
def test_the_lines_suggest_a_decline_when_every_line_that_counts_is_undesirable(
    given: list[tuple[str, Tier]], dropped: tuple[str, ...], suggested: bool
) -> None:
    lines = [_line(line, tier) for line, tier in given]
    assert tiers.every_line_undesirable(lines, dropped) is suggested


# -- the score settings (T15 to T17) -----------------------------------------------------------


def _values(**changes: Any) -> dict[str, Any]:
    values = {**score_settings.FIRST, **changes}
    return values


def _components(**on: Any) -> list[dict[str, Any]]:
    return [
        {"key": key, "on": key in on, "weight": on.get(key, 0)}
        for key in ("flags", "hit_ratio", "likelihood_to_bind", "profitability")
    ]


@pytest.mark.parametrize(
    ("components", "problem"),
    [
        (_components(hit_ratio=100), "the flag score is always ticked"),
        (_components(flags=0), "the flag score needs a weight above zero"),
        (_components(flags=50, likelihood_to_bind=50), "likelihood to bind is not available yet"),
        (_components(flags=50, profitability=50), "profitability is not available yet"),
        (
            _components(flags=40, hit_ratio=30, likelihood_to_bind=30),
            "the hit ratio and the likelihood to bind cannot both be ticked",
        ),
    ],
)
def test_the_check_holds_the_components_to_what_triage_can_work_out(
    components: list[dict[str, Any]], problem: str
) -> None:
    with pytest.raises(score_settings.SettingsRefused) as refused:
        score_settings.check(_values(components=components))
    assert any(p.startswith(problem) for p in refused.value.problems), refused.value.problems


def test_the_check_holds_the_tier_values_in_order_and_na_has_none() -> None:
    with pytest.raises(score_settings.SettingsRefused) as refused:
        score_settings.check(
            _values(tier_values={"preferred": 2, "considered": 2, "undesirable": 1, "na": 0})
        )
    assert refused.value.problems == [
        "N/A has no value: it is left out of the average",
        "Preferred must have the highest value and Undesirable the lowest",
    ]
    checked = score_settings.check(_values(components=_components(flags=70, hit_ratio=30)))
    assert [(c["key"], c["on"], c["weight"]) for c in checked["components"]] == [
        ("flags", True, Decimal(70)),
        ("hit_ratio", True, Decimal(30)),
        ("likelihood_to_bind", False, Decimal(0)),
        ("profitability", False, Decimal(0)),
    ]


def _structure_1_world(db: Session, person: Person) -> ConfigVersion:
    """An organisation whose approved score settings are of the earlier structure: the
    seeded version superseded and one of structure 1 approved in its place."""
    org = person(RoleKey.CONFIGURATION_OWNER).organisation_id
    seeded = current_version(db, org, ConfigKind.SCORE_SETTINGS)
    assert seeded is not None
    seeded.status = VersionStatus.SUPERSEDED
    db.flush()
    earlier = ConfigVersion(
        organisation_id=org,
        kind=ConfigKind.SCORE_SETTINGS,
        number=seeded.number + 100,
        status=VersionStatus.APPROVED,
        origin=VersionOrigin.MANUAL,
    )
    db.add(earlier)
    db.flush()
    # The first settings of the earlier structure (contract P15).
    values: dict[str, Any] = {
        "weight_appetite": Decimal(50),
        "weight_profitability": Decimal(30),
        "weight_hit_ratio": Decimal(20),
        "points_prefer": Decimal(10),
        "tier_points": {"1": Decimal(90), "2": Decimal(65), "3": Decimal(40), "4": Decimal(15)},
        "hit_ratio_k": Decimal(10),
    }
    db.add(
        ScoreSettings(
            organisation_id=org,
            version_id=earlier.id,
            structure=1,
            **{
                k: values[k]
                for k in ("weight_appetite", "weight_profitability", "weight_hit_ratio")
            },
            points_prefer=values["points_prefer"],
            points_flag=Decimal(12),
            tier_points={k: str(v) for k, v in values["tier_points"].items()},
            hit_ratio_k=values["hit_ratio_k"],
            hit_ratio_min_quotes=8,
        )
    )
    db.flush()
    return earlier


def test_triage_waits_saying_so_while_the_approved_settings_are_of_the_earlier_structure(
    db: Session, person: Person
) -> None:
    earlier = _structure_1_world(db, person)
    with pytest.raises(run.NotReady, match="earlier structure"):
        run.current_versions(db, earlier.organisation_id)
    settings = score_settings.settings_of(db, earlier)
    assert settings is not None and not settings.scorable
    assert score_settings.problems_of(settings)[0].endswith(
        "is of the earlier structure: edit it, which gives it the components and the tier "
        "values, or discard it"
    )
    # A draft started from it is of structure 2, with the numbers both structures hold.
    draft = score_settings.create_draft(db, person(RoleKey.CONFIGURATION_OWNER))
    started = score_settings.settings_of(db, draft)
    assert started is not None and started.structure == 2
    assert (started.points_flag, started.hit_ratio_min_quotes) == (Decimal(12), 8)
    assert started.tier_values == VALUES
    # Settings are approved, though of the earlier structure: it is replayed before it is
    # submitted (20.4, T15).
    assert approval.READY[ConfigKind.SCORE_SETTINGS](db, draft) == [
        "replay it first: no finished replay holds the numbers it holds now, so its effect on "
        "the order has not been seen"
    ]


def test_a_score_kept_from_the_earlier_structure_is_shown_as_kept_and_never_worked_out_again(
    client: TestClient, sign_in: SignIn, db: Session, person: Person
) -> None:
    earlier = _structure_1_world(db, person)
    submission = db.scalars(
        select(Submission)
        .join(Score, (Score.submission_id == Submission.id) & Score.is_current.is_(True))
        .where(Submission.stage == Stage.TRIAGED)
        .order_by(Submission.reference)
        .limit(1)
    ).one()
    score = current_score(db, submission)
    assert score is not None
    score.structure, score.tier, score.settings_version_id = 1, Tier.CAUTION, earlier.id
    score.factors = {
        "factors": [{"key": "appetite", "label": "Appetite fit", "value": "35.00",
                     "weight": "50.00", "weight_used": "62.50"}],
        "reasons": [{"text": "Caution: a rule of before", "helps": False, "factor": "appetite"}],
        "lines": [],
    }  # fmt: skip
    db.flush()
    body = client.get(f"/api/submissions/{submission.id}/triage", headers=sign_in("priya")).json()
    assert (body["structure"], body["score"]["tier"]) == (1, "caution")
    assert body["earlier_structure"].startswith("Worked out under the earlier structure")
    assert body["tier"] is None and body["likelihood_to_bind"] is None and body["flags"] is None
    assert "factors" not in body["score"] and body["score"]["reasons"][0]["text"]
    assert body["score"]["reasons"][0]["marks"] == []
    assert body["how_worked_out"][0].startswith("Worked out under the earlier structure")
    # A changed value does not work it out again under settings no submission is scored under.
    assert run.rerun_kept(db, submission) is None
    assert current_score(db, submission).id == score.id  # type: ignore[union-attr]
    row = next(
        r
        for r in client.get(
            "/api/submissions", headers=sign_in("priya"), params={"q": submission.reference}
        ).json()["items"]
        if r["id"] == str(submission.id)
    )
    assert (row["structure"], row["line_tiers"], row["likelihood_to_bind"]) == (1, [], None)


# -- the first replay of structure 2 (20.4) ------------------------------------------------------


def test_the_first_settings_of_structure_2_are_replayed_against_kept_scores_then_approved(
    db: Session, person: Person
) -> None:
    earlier = _structure_1_world(db, person)
    org = earlier.organisation_id
    owner = person(RoleKey.CONFIGURATION_OWNER)
    with pytest.raises(replay.Refused, match="earlier structure"):
        replay.start(
            db,
            owner,
            org,
            {ConfigKind.SCORE_SETTINGS.value: str(earlier.id)},
            ReplayScope.OPEN_BOOK,
        )
    draft = score_settings.create_draft(db, owner)
    chosen = {ConfigKind.SCORE_SETTINGS.value: str(draft.id)}

    open_book = replay.execute(db, replay.start(db, owner, org, chosen, ReplayScope.OPEN_BOOK))
    assert open_book.counts["compared_with"] == "kept"
    assert open_book.counts["tier_changed"] is None
    results = db.scalars(select(ReplayResult).where(ReplayResult.run_id == open_book.id)).all()
    assert results
    for result in results:
        kept = result.factors["current"]
        assert kept["kept"] is True and kept["value"] is None and kept["rank"] >= 1
    ranks = sorted(r.factors["rank"] for r in results)
    assert ranks == list(range(1, len(results) + 1))

    closed = replay.execute(db, replay.start(db, owner, org, chosen, ReplayScope.CLOSED_HISTORY))
    assert closed.counts["compared_with"] == "nothing"
    assert closed.counts["tiers"]["current"] == {}
    assert all(
        r.factors["current"] is None
        for r in db.scalars(select(ReplayResult).where(ReplayResult.run_id == closed.id))
    )

    submitted_round = approval.submit(db, owner, draft, "The first settings of structure 2")
    with pytest.raises(approval.ApprovalRefused, match="someone else"):
        approval.approve(db, owner, draft, expected_round=submitted_round.round)
    approval.approve(
        db, person(RoleKey.CONFIGURATION_APPROVER), draft, expected_round=submitted_round.round
    )
    assert run.rescore_all(db, org, person(RoleKey.UNDERWRITING_MANAGER)) > 0
    # Re-scored, each file reads as the replay said it would.
    for result in results:
        submission = db.get_one(Submission, result.submission_id)
        if submission.stage not in run.SCORED_STAGES:
            continue
        now = current_score(db, submission)
        assert now is not None and now.structure == 2
        assert (now.state, now.tier, now.value) == (result.state, result.tier, result.value)


# -- the colour of a "look for" (T13) ---------------------------------------------------------


def _playbook_draft(db: Session, person: Person) -> ConfigVersion:
    from app.rules.loader import load_rules_file

    owner = person(RoleKey.CONFIGURATION_OWNER)
    return load_rules_file(
        db, owner, ConfigKind.PLAYBOOK, PLAYBOOK_FLAGS.read_bytes(), PLAYBOOK_FLAGS.name
    )


def _with_colour(colour: str | None, row: int = 2) -> bytes:
    book = load_workbook(PLAYBOOK_FLAGS)
    sheet = book["Look for"]
    header = [c.value for c in sheet[1]]
    sheet.cell(row, header.index("Colour") + 1).value = colour
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def test_the_rules_file_gives_a_look_for_its_colour_red_when_empty(
    db: Session, person: Person
) -> None:
    org = person(RoleKey.CONFIGURATION_OWNER).organisation_id
    parsed = parse(db, org, ConfigKind.PLAYBOOK, PLAYBOOK_FLAGS.read_bytes())
    assert {c for _, _, c in parsed.look_fors} == {FlagColour.RED}
    green = parse(db, org, ConfigKind.PLAYBOOK, _with_colour("Green"))
    assert green.look_fors[0][2] == FlagColour.GREEN
    assert {c for _, _, c in green.look_fors[1:]} == {FlagColour.RED}
    with pytest.raises(LoadRefused) as refused:
        parse(db, org, ConfigKind.PLAYBOOK, _with_colour("amber"))
    assert "a colour is red or green, not 'amber'" in str(refused.value)


def test_the_configuration_owner_gives_a_look_for_its_colour(
    client: TestClient, sign_in: SignIn, db: Session, person: Person
) -> None:
    version = _playbook_draft(db, person)
    db.commit()
    look_for = db.scalars(
        select(GuideNote).where(
            GuideNote.version_id == version.id, GuideNote.kind == GuideNoteKind.LOOK_FOR
        )
    ).first()
    assert look_for is not None and look_for.colour == FlagColour.RED  # loaded empty: red
    owner = sign_in("margarethe")
    given = client.post(
        f"/api/config/notes/{look_for.id}/decision",
        headers=owner,
        json={"decision": "confirmed", "colour": "green"},
    )
    assert given.status_code == 200, given.text
    assert (given.json()["colour"], given.json()["decision"]) == ("green", "confirmed")
    note = db.scalars(
        select(GuideNote).where(
            GuideNote.version_id == version.id, GuideNote.kind == GuideNoteKind.NOTE
        )
    ).first()
    assert note is not None, "the playbook's expected flags hold plain notes"
    refused = client.post(
        f"/api/config/notes/{note.id}/decision",
        headers=owner,
        json={"decision": "confirmed", "colour": "green"},
    )
    assert refused.status_code == 422 and "look for" in refused.json()["detail"]
    # The approver reads but does not give colours.
    assert (
        client.post(
            f"/api/config/notes/{look_for.id}/decision",
            headers=sign_in("silas"),
            json={"decision": "confirmed", "colour": "red"},
        ).status_code
        == 403
    )


def _passage(db: Session, version: ConfigVersion, locator: str) -> GuidePassage:
    passage = GuidePassage(
        organisation_id=version.organisation_id,
        version_id=version.id,
        ordinal=1,
        kind=PassageKind.TABLE_CELL,
        locator=locator,
        text="Look for a good sign",
        disposition=PassageDisposition.UNDECIDED,
    )
    db.add(passage)
    db.flush()
    return passage


def test_a_carried_green_look_for_stays_green_in_the_next_version(
    db: Session, person: Person
) -> None:
    owner = person(RoleKey.CONFIGURATION_OWNER)
    base = ConfigVersion(
        organisation_id=owner.organisation_id,
        kind=ConfigKind.PLAYBOOK,
        number=900,
        status=VersionStatus.SUPERSEDED,
        origin=VersionOrigin.MANUAL,
    )
    db.add(base)
    db.flush()
    db.add(
        GuideNote(
            organisation_id=base.organisation_id,
            version_id=base.id,
            passage_id=_passage(db, base, "Playbook!Z9").id,
            text="A safety programme with a named manager.",
            kind=GuideNoteKind.LOOK_FOR,
            colour=FlagColour.GREEN,
            origin=RuleOrigin.LOADED,
            decision=Decision.CONFIRMED,
        )
    )
    draft = ConfigVersion(
        organisation_id=base.organisation_id,
        kind=ConfigKind.PLAYBOOK,
        number=901,
        status=VersionStatus.DRAFT,
        origin=VersionOrigin.UPLOAD,
        based_on_version_id=base.id,
    )
    db.add(draft)
    db.flush()
    passage = _passage(db, draft, "Playbook!Z9")
    found = drafting.Draft(
        model="test",
        prompt_version="test",
        look_fors=[drafting.DraftedNote("P1", "A safety programme with a named manager.")],
    )
    counts = drafting.store(db, draft, found, {"P1": passage.id})
    assert counts["look_fors"] == 1
    carried = db.scalars(select(GuideNote).where(GuideNote.version_id == draft.id)).one()
    assert (carried.origin, carried.decision, carried.colour) == (
        RuleOrigin.CARRIED,
        Decision.CONFIRMED,
        FlagColour.GREEN,
    )


def test_a_spotted_flag_takes_its_passages_colour_never_the_models(db: Session) -> None:
    submission = db.scalars(
        select(Submission)
        .where(Submission.stage == Stage.IN_REVIEW, Submission.documents.any())
        .order_by(Submission.reference)
        .limit(1)
    ).one()
    playbook = current_version(db, submission.organisation_id, ConfigKind.PLAYBOOK)
    assert playbook is not None
    note = db.scalars(
        select(GuideNote).where(
            GuideNote.version_id == playbook.id,
            GuideNote.kind == GuideNoteKind.LOOK_FOR,
            GuideNote.passage_id.is_not(None),
        )
    ).first()
    assert note is not None
    note.colour = FlagColour.GREEN
    db.flush()
    document = db.scalars(
        select(Document).where(Document.submission_id == submission.id).limit(1)
    ).one()
    # The model's answer names no colour (its schema has none); one it slips in is not read.
    reply = Reply(
        data={
            "found": [
                {"look_for": "L1", "source": "D1", "page": 1, "quote": "a quote here",
                 "statement": "A good sign", "colour": "red"}
            ]
        },
        model="test",
    )  # fmt: skip
    reading = spotting.store(
        db,
        submission,
        playbook,
        reply,
        {"L1": LookFor(note, None, Scope(None, None))},
        {"D1": document},
        {},
    )
    assert reading.found == 1
    flag = db.scalars(
        select(SpottedFlag).where(
            SpottedFlag.submission_id == submission.id,
            SpottedFlag.statement == "A good sign",
            SpottedFlag.passage_id == note.passage_id,
        )
    ).one()
    assert flag.colour == FlagColour.GREEN
    assert "colour" not in str(prompts.SPOT_SCHEMA)


def test_the_queue_says_which_scores_are_preliminary(client: TestClient, sign_in: SignIn) -> None:
    rows = client.get(
        "/api/submissions", headers=sign_in("priya"), params={"tab": "to_work", "page_size": 200}
    ).json()["items"]
    scored = [r for r in rows if r["structure"] == 2]
    assert scored
    # No AI check has run on the seeded book, so every score in it is preliminary; a file
    # suggested for a decline shows no score to call so.
    for row in scored:
        expected = "preliminary" if row["score_state"] == "scored" else None
        assert row["score_label"] == expected
    suggested = [r for r in scored if r["score_state"] == "decline_suggested"]
    assert suggested
    for row in suggested:
        assert row["reasons"] and all(r["decline"] for r in row["reasons"])


# -- the expiring premium and the estimated mark (T7 to T10) -------------------------------------


def _two_lines(db: Session, person: Person) -> Submission:
    """A triaged submission whose every line, two or more, is in its tier's average, none
    with an expiring premium, assigned to an underwriter."""
    underwriter = person(RoleKey.UNDERWRITER)
    for submission in db.scalars(
        select(Submission)
        .join(Score, (Score.submission_id == Submission.id) & Score.is_current.is_(True))
        .where(Submission.stage == Stage.TRIAGED)
        .order_by(Submission.reference)
    ):
        coverage = submission.requested_coverage or {}
        score = current_score(db, submission)
        averaged = ((score.factors if score else {}).get("tier") or {}).get("lines", [])
        if (
            len(averaged) == len(submission.lines) >= 2
            and not submission.dropped
            and not any(
                (coverage.get(line) or {}).get("expiring_premium") for line in submission.lines
            )
        ):
            submission.assigned_underwriter_id = underwriter.id
            db.flush()
            return submission
    raise AssertionError("the seeded book has a triaged file of two lines with no premium")


def _first(user: User) -> str:
    return user.name.split()[0].lower()


def _enter(
    client: TestClient, headers: dict[str, str], submission: Submission, line: str, **body: Any
) -> Any:
    return client.post(
        f"/api/submissions/{submission.id}/values",
        headers={**headers, "X-Submission-Version": str(submission.version)},
        json={"path": f"coverage.{line}.expiring_premium", **body},
    )


def test_only_the_assigned_underwriter_or_one_who_may_assign_gives_the_premium(
    client: TestClient, sign_in: SignIn, db: Session, person: Person
) -> None:
    submission = _two_lines(db, person)
    db.commit()
    mine = person(RoleKey.UNDERWRITER)
    other = next(
        u
        for u in db.scalars(select(User).order_by(User.name))
        if RoleKey.UNDERWRITER in u.role_keys and u.id != mine.id
    )
    line = submission.lines[0]
    theirs = sign_in(_first(other))
    refused = _enter(client, theirs, submission, line, value="5000")
    assert refused.status_code in (409, 422), refused.text
    body = client.get(f"/api/submissions/{submission.id}/triage", headers=theirs).json()
    assert not [e for e in body["enterable"] if e["path"].endswith(".expiring_premium")]
    own = client.get(
        f"/api/submissions/{submission.id}/triage", headers=sign_in(_first(mine))
    ).json()
    offered = [e for e in own["enterable"] if e["path"].endswith(".expiring_premium")]
    assert {e["path"] for e in offered} == {
        f"coverage.{x}.expiring_premium" for x in submission.lines
    }
    assert all(e["may_be_estimated"] and e["kind"] == "money" for e in offered)


def test_an_estimated_premium_weighs_the_tier_once_every_line_holds_one(
    client: TestClient, sign_in: SignIn, db: Session, person: Person
) -> None:
    submission = _two_lines(db, person)
    db.commit()
    headers = sign_in(_first(person(RoleKey.UNDERWRITER)))
    first, *rest = submission.lines
    given = _enter(client, headers, submission, first, value="40000", estimated=True)
    assert given.status_code == 200, given.text
    body = given.json()
    line = next(x for x in body["lines"] if x["line"] == first)
    assert line["premium"] == {
        "amount": "40000.00",
        "source": "given by a person",
        "estimated": True,
        "confirmed": True,
        "fact_id": line["premium"]["fact_id"],
    }
    assert body["tier"]["weighted"] is False
    assert "no expiring premium" in body["tier"]["why_not_weighted"]
    db.expire_all()
    for other in rest:
        refreshed = db.get_one(Submission, submission.id)
        answer = _enter(client, headers, refreshed, other, value="10000")
        assert answer.status_code == 200, answer.text
        body = answer.json()
        db.expire_all()
    tier = body["tier"]
    assert tier["weighted"] is True and tier["estimates"] == 1
    assert {x["weight"] for x in tier["lines"]} == {"40000.00", "10000.00"}
    assert tier["words"].endswith("1 of the weights is an estimate.")
    fact = db.scalars(
        select(Fact).where(
            Fact.submission_id == submission.id,
            Fact.field == f"requested_coverage.{first}.expiring_premium",
        )
    ).one()
    assert fact.estimated and fact.source_type == FactSource.USER


def test_estimated_is_refused_on_a_field_that_takes_none_and_from_a_reader(
    client: TestClient, sign_in: SignIn, db: Session, person: Person
) -> None:
    from app import facts

    submission = _two_lines(db, person)
    spec = schema_fields.INSURED.field("sic_code")
    assert spec is not None and not spec.may_be_estimated
    with pytest.raises(facts.ValueRefused, match="cannot be given as an estimate"):
        facts.may_mark_estimated(spec, True)
    # The database holds the mark to a person's value (T8): a reader's fact cannot carry it.
    reader_fact = db.scalars(
        select(Fact).where(Fact.submission_id == submission.id, Fact.source_type != FactSource.USER)
    ).first()
    assert reader_fact is not None
    with pytest.raises(IntegrityError), db.begin_nested():
        reader_fact.estimated = True
        db.flush()


def test_the_summary_never_cites_the_expiring_premium(db: Session, person: Person) -> None:
    from app.risk import summary

    found = next(
        s
        for s in db.scalars(select(Submission).order_by(Submission.reference))
        if any(
            ((s.requested_coverage or {}).get(line) or {}).get("expiring_premium")
            for line in s.lines
        )
    )
    sources = summary.gather(db, found)
    assert not [s for s in sources.items.values() if "expiring premium" in s.label.lower()]


# -- the summary's sources -------------------------------------------------------------


class _Rows:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return self._rows

    def __iter__(self) -> Iterator[Any]:
        return iter(self._rows)


def _sources(db: Session, submission: Submission) -> list[tuple[Any, ...]]:
    from app.risk import summary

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


# -- what the first review of Part 2 found -------------------------------------------------


def test_a_one_line_average_does_not_say_it_was_weighted() -> None:
    found = tiers.average(
        [_line("general_liability", Tier.PREFERRED, "9000"), _line("excess", Tier.NA)], VALUES
    )
    assert (found.tier, found.weighted, found.why_not_weighted) == (Tier.PREFERRED, False, None)
    assert (
        found.words()
        == "Preferred: the tier of general liability Preferred, the one line with a value."
    )


def test_every_line_dropped_is_said_as_that() -> None:
    found = tiers.average(
        [_line("general_liability", Tier.PREFERRED)], VALUES, dropped={"general_liability"}
    )
    assert (found.tier, found.words()) == (Tier.NONE, "Unknown: every line requested was dropped.")


def test_the_tier_counts_the_weights_no_person_has_confirmed() -> None:
    unconfirmed = Premium(Decimal(30000), "the workbench's reader", confirmed=False)
    found = tiers.average(
        [
            LineIn("general_liability", "General liability", Tier.PREFERRED, unconfirmed),
            _line("excess", Tier.UNDESIRABLE, "10000", estimated=True),
        ],
        VALUES,
    )
    assert (found.weighted, found.estimates, found.unconfirmed) == (True, 1, 1)
    assert found.words().endswith(
        "1 of the weights is an estimate and 1 is a figure a reader gave that no person has "
        "confirmed."
    )
    assert found.as_dict()["unconfirmed"] == 1


def test_a_score_kept_from_the_earlier_structure_sorts_as_unknown() -> None:
    assert tiers.rank(Tier.ATTRACTIVE) == tiers.rank(Tier.ADVERSE) == tiers.rank(Tier.NONE)
    assert tiers.rank(Tier.UNDESIRABLE) < tiers.rank(Tier.NONE)
    rows = [
        {"id": "a", "state": "scored", "tier": "none", "value": "40", "reference": "A"},
        {"id": "b", "state": "scored", "tier": "attractive", "value": "70", "reference": "B"},
        {"id": "c", "state": "scored", "tier": "undesirable", "value": "10", "reference": "C"},
    ]
    # Unknown and a kept word together, after Undesirable, by their own scores.
    assert replay._rank(rows) == {"c": 1, "b": 2, "a": 3}


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"components": _components(flags="0.004")}, "the flag score needs a weight above zero"),
        (
            {"tier_values": {"preferred": "2.004", "considered": "2.003", "undesirable": "2.001"}},
            "Preferred must have the highest value and Undesirable the lowest",
        ),
        (
            {"tier_values": {"preferred": "x", "considered": 2, "undesirable": 1}},
            "the value of Preferred is not a number",
        ),
        ({"components": "flags"}, "the components are not a list"),
        ({"components": ["flags"]}, "a component is not a key, a tick and a weight"),
    ],
)
def test_the_settings_are_checked_as_they_are_stored(changes: dict[str, Any], problem: str) -> None:
    with pytest.raises(score_settings.SettingsRefused) as refused:
        score_settings.check(_values(**changes))
    assert problem in refused.value.problems


def test_the_settings_route_words_every_refusal(client: TestClient, sign_in: SignIn) -> None:
    owner = sign_in("margarethe")
    draft = client.post("/api/triage/settings", headers=owner).json()["waiting"]
    held = draft["settings"]
    bad = {
        **{k: held[k] for k in score_settings.NUMBERS},
        "points_flag": "many",
        "tier_values": {"preferred": "three", "considered": "2", "undesirable": "1"},
        "components": [{"key": "flags", "on": True, "weight": "heavy"}],
    }
    answer = client.put(f"/api/triage/settings/{draft['version']['id']}", headers=owner, json=bad)
    assert answer.status_code == 422
    detail = answer.json()["detail"]
    assert isinstance(detail, str)
    for said in (
        "points flag is not a number",
        "the value of Preferred is not a number",
        "the weight of flag score is not a number",
    ):
        assert said in detail


def test_a_settings_version_of_the_earlier_structure_submitted_before_is_not_approved(
    db: Session, person: Person
) -> None:
    from app.models import Approval

    earlier = _structure_1_world(db, person)
    earlier.status = VersionStatus.SUBMITTED
    db.add(
        Approval(
            organisation_id=earlier.organisation_id,
            version_id=earlier.id,
            round=1,
            submitted_by_user_id=person(RoleKey.CONFIGURATION_OWNER).id,
            submitted_at=earlier.created_at,
        )
    )
    db.flush()
    with pytest.raises(approval.ApprovalRefused, match="earlier structure: edit it"):
        approval.approve(db, person(RoleKey.CONFIGURATION_APPROVER), earlier, expected_round=1)


def test_a_malformed_proposal_of_the_assistant_is_a_problem_not_a_failure(
    db: Session, person: Person
) -> None:
    from app.triage import assistant

    owner = person(RoleKey.CONFIGURATION_OWNER)
    version = assistant.start(db, owner)
    for proposed in (
        {"components": [{"key": "flags", "on": True, "weight": "lots"}]},
        {"components": [{"key": "flags"}]},
        {"tier_values": [{"tier": "preferred", "value": "high"}]},
        {"points_flag": "many"},
    ):
        kept = assistant._settings(db, owner, version, proposed)
        assert "settings_problem" in kept, proposed


def _reader_premium(db: Session, person: Person) -> tuple[Submission, Fact]:
    """A triaged file assigned to the first underwriter, with a premium a reader gave."""
    underwriter = person(RoleKey.UNDERWRITER)
    for submission in db.scalars(
        select(Submission).where(Submission.stage == Stage.TRIAGED).order_by(Submission.reference)
    ):
        fact = db.scalars(
            select(Fact).where(
                Fact.submission_id == submission.id,
                Fact.field.like("requested_coverage.%.expiring_premium"),
                Fact.source_type != FactSource.USER,
            )
        ).first()
        if fact is not None:
            submission.assigned_underwriter_id = underwriter.id
            db.flush()
            return submission, fact
    raise AssertionError("the seeded book has a triaged file with a premium the email gave")


def _override(
    client: TestClient, headers: dict[str, str], submission: Submission, fact: Fact, **body: Any
) -> Any:
    return client.post(
        f"/api/facts/{fact.id}/override",
        headers={**headers, "X-Submission-Version": str(submission.version)},
        json={"reason": "The broker corrected it by phone", **body},
    )


def test_correcting_the_premium_as_an_estimate_is_the_assigned_underwriters(
    client: TestClient, sign_in: SignIn, db: Session, person: Person
) -> None:
    from app.workflow import ownership

    submission, fact = _reader_premium(db, person)
    db.commit()
    mine = person(RoleKey.UNDERWRITER)
    other = next(
        u
        for u in db.scalars(select(User).order_by(User.name))
        if RoleKey.UNDERWRITER in u.role_keys and u.id != mine.id
    )
    refused = _override(
        client, sign_in(_first(other)), submission, fact, value="7000", estimated=True
    )
    assert (refused.status_code, refused.json()["detail"]) == (409, ownership.NOT_ASSIGNED)

    # A field that takes no estimate: refused, nothing written.
    state = db.scalars(
        select(Fact).where(
            Fact.submission_id == submission.id, Fact.field.like("%.governing_state")
        )
    ).first()
    assert state is not None
    kept = (state.value, state.status, state.estimated)
    wrong = _override(client, sign_in(_first(mine)), submission, state, value="TX", estimated=True)
    assert wrong.status_code == 422
    db.refresh(state)
    assert (state.value, state.status, state.estimated) == kept

    # The reader's premium corrected as an estimate becomes the person's.
    given = _override(client, sign_in(_first(mine)), submission, fact, value="7000", estimated=True)
    assert given.status_code == 200, given.text
    db.expire_all()
    fact = db.get_one(Fact, fact.id)
    assert (fact.estimated, fact.source_type, fact.status) == (True, FactSource.USER, "overridden")

    # Unticked, with the same value, by a person who may assign: the mark goes.
    submission = db.get_one(Submission, submission.id)
    untick = _override(
        client, sign_in("constance"), submission, fact, value="7000", estimated=False
    )
    assert untick.status_code == 200, untick.text
    db.expire_all()
    assert db.get_one(Fact, fact.id).estimated is False

    # Handed off, it is refused.
    submission = db.get_one(Submission, submission.id)
    submission.stage = Stage.READY_FOR_RATING
    db.commit()
    late = _override(client, sign_in(_first(mine)), submission, fact, value="8000")
    assert late.status_code == 409


def test_values_refuses_the_mark_on_a_field_that_takes_none(
    client: TestClient, sign_in: SignIn, db: Session, person: Person
) -> None:
    submission = _two_lines(db, person)
    db.commit()
    headers = {
        **sign_in(_first(person(RoleKey.UNDERWRITER))),
        "X-Submission-Version": str(submission.version),
    }
    facts_before = db.scalar(
        select(func.count()).select_from(Fact).where(Fact.submission_id == submission.id)
    )
    for path in ("insured.annual_revenue", "custom.anything"):
        answer = client.post(
            f"/api/submissions/{submission.id}/values",
            headers=headers,
            json={"path": path, "value": "5", "estimated": True},
        )
        assert answer.status_code == 422, (path, answer.text)
    not_requested = next(
        x for x in ("excess", "property", "workers_compensation") if x not in submission.lines
    )
    answer = client.post(
        f"/api/submissions/{submission.id}/values",
        headers=headers,
        json={"path": f"coverage.{not_requested}.expiring_premium", "value": "5000"},
    )
    assert answer.status_code == 422 and "does not request" in answer.json()["detail"]
    db.expire_all()
    assert (
        db.scalar(select(func.count()).select_from(Fact).where(Fact.submission_id == submission.id))
        == facts_before
    )


def test_the_premium_is_given_from_extracted(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = db.scalars(
        select(Submission).where(Submission.stage == Stage.EXTRACTED).order_by(Submission.reference)
    ).first()
    assert submission is not None
    coverage = submission.requested_coverage or {}
    line = next(x for x in submission.lines if not (coverage.get(x) or {}).get("expiring_premium"))
    answer = client.post(
        f"/api/submissions/{submission.id}/values",
        headers={**sign_in("constance"), "X-Submission-Version": str(submission.version)},
        json={"path": f"coverage.{line}.expiring_premium", "value": "6400", "estimated": True},
    )
    assert answer.status_code == 200, answer.text
    db.expire_all()
    fact = db.scalars(
        select(Fact).where(
            Fact.submission_id == submission.id,
            Fact.field == f"requested_coverage.{line}.expiring_premium",
        )
    ).one()
    assert fact.estimated and Decimal(str(fact.value)) == Decimal(6400)
    # Another value is still given only at triage.
    other = client.post(
        f"/api/submissions/{submission.id}/values",
        headers={
            **sign_in("constance"),
            "X-Submission-Version": str(db.get_one(Submission, submission.id).version),
        },
        json={"path": "insured.annual_revenue", "value": "1000000"},
    )
    assert other.status_code == 409


def test_the_emails_premiums_become_facts_and_unclear_ones_go_to_a_person() -> None:
    from app.intake import pipeline

    entry = {
        "expiring_premiums": [
            {"line": "general_liability", "amount": "$58,000"},
            {"line": "property", "amount": "$1,000"},
            {"line": "general_liability", "amount": "58000"},
            {"line": "commercial_auto", "amount": "about forty thousand"},
            {"line": "excess", "amount": "$1,234.50"},
            {"line": "excess", "amount": "$2,000"},
            {"line": "workers_compensation", "amount": "($500)"},
        ]
    }
    lines = ["general_liability", "commercial_auto", "excess", "workers_compensation"]
    found, unclear = pipeline._premiums(entry, lines)
    # The same figure twice is one; an unrequested line is left out.
    assert found == {
        "general_liability": Decimal("58000.00"),
        "workers_compensation": Decimal("-500.00"),
    }
    assert [(n["code"], n["message"]) for n in unclear] == [
        (
            "premium_unclear",
            "The email's expiring premium for commercial auto cannot be read as an amount: a "
            "person gives the figure",
        ),
        (
            "premium_unclear",
            "The email gives two different expiring premiums for excess: a person gives the figure",
        ),
    ]


def test_an_unclear_premium_stays_on_the_file_until_its_line_has_a_figure(
    upload: Callable[..., dict[str, Any]],
    model: Any,
    inbox: Any,
    db: Session,
    client: TestClient,
    sign_in: SignIn,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Through `process_email`, as intake runs it: the check across documents rewrites the
    attention, and the unclear premium is kept until its line has a figure."""
    rendered = inbox.standard
    truth, _ = inbox.truth(rendered.submission_references[0])
    line = truth.lines[0]
    read = model._read

    def unclear(text: str) -> dict[str, Any]:
        found: dict[str, Any] = read(text)
        for entry in found.get("submissions", []):
            entry["expiring_premiums"] = [{"line": line, "amount": "about forty thousand"}]
        return found

    monkeypatch.setattr(model, "_read", unclear)
    email = upload(rendered)
    assert email["status"] == "processed", email["attention"]
    submission = db.get_one(Submission, uuid.UUID(email["submissions"][0]["id"]))
    db.refresh(submission)
    held = [a for a in submission.attention if a["code"] == "premium_unclear"]
    assert [a["fields"] for a in held] == [[f"requested_coverage.{line}.expiring_premium"]]
    assert "cannot be read as an amount" in held[0]["message"]
    # A person gives the figure: the item goes.
    from app import facts

    facts.enter_value(
        db, submission, f"coverage.{line}.expiring_premium", "40000", sign_in_user(db, "constance")
    )
    assert not [a for a in submission.attention if a["code"] == "premium_unclear"]


def sign_in_user(db: Session, first: str) -> User:
    return db.scalars(select(User).where(User.name.startswith(first.title()))).one()


def test_an_emails_premium_lands_through_process_email(
    upload: Callable[..., dict[str, Any]], model: Any, inbox: Any, db: Session
) -> None:
    rendered = next(
        e
        for e in inbox.emails
        if e.expected == "new_submission"
        and len(e.submission_references) == 1
        and any(
            (block := getattr(inbox.truth(e.submission_references[0])[0].requested_coverage, x))
            is not None
            and block.expiring_premium is not None
            for x in inbox.truth(e.submission_references[0])[0].lines
        )
    )
    truth, _ = inbox.truth(rendered.submission_references[0])
    email = upload(rendered)
    assert email["status"] == "processed", email["attention"]
    submission = db.get_one(Submission, uuid.UUID(email["submissions"][0]["id"]))
    for line in truth.lines:
        block = getattr(truth.requested_coverage, line)
        if block is None or block.expiring_premium is None:
            continue
        fact = db.scalars(
            select(Fact).where(
                Fact.submission_id == submission.id,
                Fact.field == f"requested_coverage.{line}.expiring_premium",
            )
        ).first()
        assert fact is not None and Decimal(str(fact.value)) == block.expiring_premium
        assert fact.estimated is False and fact.source_type != FactSource.USER


def test_a_file_read_under_the_playbook_in_force_says_when(db: Session) -> None:
    from app import activity
    from app.triage.score import Playbook, _reading

    submission = db.scalars(
        select(Submission).where(Submission.stage == Stage.IN_REVIEW).order_by(Submission.reference)
    ).first()
    playbook = current_version(db, submission.organisation_id, ConfigKind.PLAYBOOK)  # type: ignore[union-attr]
    assert submission is not None and playbook is not None

    def read_under(version_id: str) -> None:
        activity.record(
            db,
            organisation_id=submission.organisation_id,
            action=spotting.READ,
            subject_type="submission",
            subject_id=submission.id,
            submission_id=submission.id,
            summary="Read for the playbook",
            actor_type=ActorType.MODEL,
            actor_label="stand-in",
            details={"version_id": version_id},
        )
        db.flush()

    read_under(str(uuid.uuid4()))
    assert _reading(db, submission, Playbook(playbook, [])) is None, "an earlier version: not read"
    read_under(str(playbook.id))
    read = _reading(db, submission, Playbook(playbook, []))
    assert read is not None and read["version"] == playbook.number and read["at"]


def test_a_reading_that_spots_nothing_clears_not_read_yet(db: Session) -> None:
    class SpotsNothing:
        model = "stand-in"

        def structured(self, **kwargs: Any) -> Reply:
            return Reply(data={"found": []}, model=self.model)

    for submission in db.scalars(
        select(Submission).where(Submission.stage == Stage.IN_REVIEW).order_by(Submission.reference)
    ):
        playbook = current_version(db, submission.organisation_id, ConfigKind.PLAYBOOK)
        reading = spotting.read(db, submission, playbook, client=SpotsNothing())
        if reading is None or not reading.look_fors:
            continue
        assert reading.found == 0 and reading.changed
        spotting.rescore(db, submission)
        score = current_score(db, submission)
        assert score is not None and score.factors["flags"]["read"] is not None
        assert "not read yet" not in score.factors["flags"]["words"]
        return
    raise AssertionError("a file in review is read for some look for")


def test_a_kept_score_is_never_worked_out_again_by_anything_that_scores(
    db: Session, person: Person
) -> None:
    from datetime import date

    from app.models import Organisation
    from app.triage import lines, memo
    from app.workflow import triage as actions

    earlier = _structure_1_world(db, person)
    underwriter = person(RoleKey.UNDERWRITER)
    submission = next(
        s
        for s in db.scalars(
            select(Submission)
            .where(Submission.stage == Stage.TRIAGED)
            .order_by(Submission.reference)
        )
        if len(s.lines) >= 2 and not s.dropped
    )
    submission.assigned_underwriter_id = underwriter.id
    score = current_score(db, submission)
    assert score is not None
    score.structure, score.tier, score.settings_version_id = 1, Tier.ATTRACTIVE, earlier.id
    score.factors = {"reasons": [], "lines": []}
    db.flush()
    kept = score.id

    def still_kept() -> None:
        assert current_score(db, submission).id == kept  # type: ignore[union-attr]

    with pytest.raises(actions.Refused, match="earlier structure"):
        actions.rescore(db, submission, underwriter)
    with pytest.raises(run.NotReady):
        run.rescore_all(db, submission.organisation_id, underwriter)
    still_kept()
    assert run.rerun_kept(db, submission) is None
    lines.drop(db, submission, underwriter, submission.lines[-1], "Placed elsewhere")
    still_kept()
    line = submission.lines[0]
    actions.enter_value(db, submission, underwriter, f"coverage.{line}.expiring_premium", "5000")
    still_kept()
    organisation = db.get_one(Organisation, submission.organisation_id)
    memo.refresh_stale(db, organisation, date(2026, 11, 16))
    still_kept()
    appetite = current_version(db, submission.organisation_id, ConfigKind.APPETITE_RULES)
    assert appetite is not None
    with pytest.raises(replay.Refused):
        replay.start(
            db,
            person(RoleKey.CONFIGURATION_OWNER),
            submission.organisation_id,
            {ConfigKind.APPETITE_RULES.value: str(appetite.id)},
            ReplayScope.OPEN_BOOK,
        )
    playbook = current_version(db, submission.organisation_id, ConfigKind.PLAYBOOK)
    assert playbook is not None
    note = db.scalars(
        select(GuideNote).where(
            GuideNote.version_id == playbook.id,
            GuideNote.kind == GuideNoteKind.LOOK_FOR,
            GuideNote.passage_id.is_not(None),
        )
    ).first()
    assert note is not None
    document = db.scalars(select(Document).limit(1)).one()
    flag = SpottedFlag(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        version_id=playbook.id,
        passage_id=note.passage_id,
        document_id=document.id,
        page=1,
        quote="a quote",
        evidence="verified",
        statement="Spotted",
        model="test",
        prompt_version="test",
        is_current=True,
    )
    db.add(flag)
    db.flush()
    spotting.decide(db, underwriter, flag, confirm=True)
    still_kept()


def test_a_colour_changed_alone_leaves_the_decision_as_it_was(db: Session, person: Person) -> None:
    from app.models import ActivityEvent
    from app.rules import versions

    version = _playbook_draft(db, person)
    owner = person(RoleKey.CONFIGURATION_OWNER)
    note = db.scalars(
        select(GuideNote).where(
            GuideNote.version_id == version.id, GuideNote.kind == GuideNoteKind.LOOK_FOR
        )
    ).first()
    assert note is not None
    versions.decide_note(db, owner, note, Decision.CONFIRMED)
    decided = (note.decided_by_user_id, note.decided_at)
    approver = person(RoleKey.CONFIGURATION_APPROVER)
    versions.decide_note(db, approver, note, Decision.CONFIRMED, FlagColour.GREEN)
    assert note.colour == FlagColour.GREEN and (note.decided_by_user_id, note.decided_at) == decided
    actions = [
        e.action
        for e in db.scalars(
            select(ActivityEvent)
            .where(ActivityEvent.subject_id == note.id)
            .order_by(ActivityEvent.occurred_at)
        )
    ]
    assert actions == ["note.decided", "note.coloured"]


def test_a_passage_cannot_take_a_second_colour(db: Session, person: Person) -> None:
    from app.rules import versions
    from app.rules.check import RuleRefused, RuleSpec

    version = _playbook_draft(db, person)
    owner = person(RoleKey.CONFIGURATION_OWNER)
    note = db.scalars(
        select(GuideNote).where(
            GuideNote.version_id == version.id,
            GuideNote.kind == GuideNoteKind.LOOK_FOR,
            GuideNote.passage_id.is_not(None),
        )
    ).first()
    assert note is not None
    spec = RuleSpec(
        name="A good sign",
        rule_set="Playbook",
        applies_to="line",
        line="general_liability",
        conditions=[("claims_5y_count", "less_than", 1)],
        outcome="prefer",
        message="No claims in five years",
    )
    # The passage's "look for" is red: a green rule on it is refused, a red one taken.
    with pytest.raises(RuleRefused, match="a passage has one colour"):
        versions.add_rule(db, owner, version, spec, note.passage_id)
    versions.add_rule(
        db, owner, version, RuleSpec(**{**spec.__dict__, "outcome": "flag"}), note.passage_id
    )
    # And the "look for" cannot then turn green.
    with pytest.raises(versions.NotALookFor, match="a passage has one colour"):
        versions.decide_note(db, owner, note, Decision.CONFIRMED, FlagColour.GREEN)
    # The loader refuses a file that gives one passage both colours.
    book = load_workbook(PLAYBOOK_FLAGS)
    rules, looks = book["Rules"], book["Look for"]
    header = [c.value for c in looks[1]]
    passage = looks.cell(2, header.index("Passage") + 1).value
    looks.cell(2, header.index("Colour") + 1).value = "green"
    rule_header = [c.value for c in rules[1]]
    rules.cell(2, rule_header.index("Passage") + 1).value = passage
    out = io.BytesIO()
    book.save(out)
    with pytest.raises(LoadRefused, match="both a red and a green flag"):
        parse(db, owner.organisation_id, ConfigKind.PLAYBOOK, out.getvalue())


def test_get_standing_says_a_kept_score_is_of_the_earlier_structure(
    db: Session, person: Person
) -> None:
    import json

    from app.agent.ledger import Ledger
    from app.agent.tools.base import ToolContext
    from app.agent.tools.reading import get_standing
    from app.enums import AgentKind, AgentRunStatus
    from app.models import AgentRun

    earlier = _structure_1_world(db, person)
    underwriter = person(RoleKey.UNDERWRITER)
    submission = db.scalars(
        select(Submission).where(Submission.stage == Stage.TRIAGED).order_by(Submission.reference)
    ).first()
    assert submission is not None
    submission.assigned_underwriter_id = underwriter.id
    score = current_score(db, submission)
    assert score is not None
    score.structure, score.tier, score.settings_version_id = 1, Tier.CAUTION, earlier.id
    score.factors = {"reasons": [], "lines": []}
    skills = current_version(db, submission.organisation_id, ConfigKind.SKILL_FILES)
    assert skills is not None
    agent_run = AgentRun(
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        agent=AgentKind.CASUALTY,
        skill_version_id=skills.id,
        requested_by_user_id=underwriter.id,
        status=AgentRunStatus.WORKING,
        run_cap=Decimal("3.00"),
        steps={},
    )
    db.add(agent_run)
    db.flush()
    ctx = ToolContext(
        db=db,
        run_id=agent_run.id,
        organisation_id=submission.organisation_id,
        submission_id=submission.id,
        user_id=underwriter.id,
        agent=agent_run.agent,
        skill_version_id=skills.id,
        web_enabled=False,
        ledger=Ledger(),
        model="claude-opus-5-5",
    )
    said = json.loads(get_standing(ctx, {}))
    found = json.dumps(said)
    assert '"tier": "Caution"' in found
    assert "Worked out under the earlier structure" in found


def test_the_estimated_mark_changed_alone_runs_triage_again(
    db: Session, person: Person, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The fact listener hears a change of the mark with the same value (the tier's count
    of estimates moves, T9), and triage, heard it, works the score out again."""
    from app import decisions

    submission, fact = _reader_premium(db, person)
    user = person(RoleKey.UNDERWRITER)
    fact.source_type, fact.source_user_id = FactSource.USER, user.id
    db.flush()
    heard: list[Any] = []
    monkeypatch.setattr(decisions, "fact_changed", lambda _db, changes: heard.extend(changes))
    fact.estimated = True
    db.flush()
    assert [(f.id, previous == f.value, status) for f, previous, status in heard] == [
        (fact.id, True, True)
    ]
    monkeypatch.undo()
    before = current_score(db, submission)
    change = decisions.FactChange(
        "submission", submission.id, fact.field, fact.value, fact.value, str(fact.status), False
    )
    run.on_facts(db, submission, [change])
    after = current_score(db, submission)
    assert after is not None and before is not None and after.id != before.id


@pytest.mark.parametrize(
    "spelling",
    [
        " coverage.{line}.expiring_premium",
        "coverage.{line}.expiring_premium ",
        "\tcoverage.{line}.expiring_premium\n",
    ],
)
def test_no_spelling_of_the_premiums_path_escapes_who_may_give_it(
    client: TestClient, sign_in: SignIn, db: Session, person: Person, spelling: str
) -> None:
    submission = _two_lines(db, person)
    db.commit()
    mine = person(RoleKey.UNDERWRITER)
    other = next(
        u
        for u in db.scalars(select(User).order_by(User.name))
        if RoleKey.UNDERWRITER in u.role_keys and u.id != mine.id
    )
    line = submission.lines[0]
    answer = client.post(
        f"/api/submissions/{submission.id}/values",
        headers={**sign_in(_first(other)), "X-Submission-Version": str(submission.version)},
        json={"path": spelling.format(line=line), "value": "5000"},
    )
    assert answer.status_code == 409, answer.text
    db.expire_all()
    assert (
        db.scalars(
            select(Fact).where(
                Fact.submission_id == submission.id,
                Fact.field == f"requested_coverage.{line}.expiring_premium",
            )
        ).first()
        is None
    )


def test_a_settings_version_is_submitted_only_after_a_replay_of_the_numbers_it_holds(
    db: Session, person: Person
) -> None:
    owner = person(RoleKey.CONFIGURATION_OWNER)
    org = owner.organisation_id
    draft = score_settings.create_draft(db, owner)
    chosen = {ConfigKind.SCORE_SETTINGS.value: str(draft.id)}
    # Never replayed: refused, saying why.
    with pytest.raises(approval.ApprovalRefused, match="replay it"):
        approval.submit(db, owner, draft)
    # Replayed, then changed: refused again.
    replay.execute(db, replay.start(db, owner, org, chosen, ReplayScope.CLOSED_HISTORY))
    held = score_settings.settings_of(db, draft)
    assert held is not None
    score_settings.edit_draft(db, owner, draft, {**held.values(), "points_flag": Decimal(20)})
    with pytest.raises(approval.ApprovalRefused, match="replay it"):
        approval.submit(db, owner, draft)
    # Replayed as it stands now: submitted.
    replay.execute(db, replay.start(db, owner, org, chosen, ReplayScope.OPEN_BOOK))
    approval.submit(db, owner, draft)
    assert draft.status == VersionStatus.SUBMITTED


def test_the_first_settings_of_an_organisation_need_no_replay(db: Session, person: Person) -> None:
    owner = person(RoleKey.CONFIGURATION_OWNER)
    seeded = current_version(db, owner.organisation_id, ConfigKind.SCORE_SETTINGS)
    assert seeded is not None
    seeded.status = VersionStatus.SUPERSEDED
    db.flush()
    draft = score_settings.create_draft(db, owner)
    approval.submit(db, owner, draft)
    assert draft.status == VersionStatus.SUBMITTED


@pytest.mark.parametrize("given", ["10.9", "10.004", "-1", "3000000000"])
def test_the_minimum_number_of_quotes_is_a_whole_number_the_column_holds(given: str) -> None:
    with pytest.raises(score_settings.SettingsRefused):
        score_settings.check(_values(hit_ratio_min_quotes=given))
    assert score_settings.check(_values(hit_ratio_min_quotes="12"))["hit_ratio_min_quotes"] == 12


def test_a_premium_is_offered_on_a_file_with_no_score_and_names_its_line(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    submission = db.scalars(
        select(Submission).where(Submission.stage == Stage.EXTRACTED).order_by(Submission.reference)
    ).first()
    assert submission is not None and current_score(db, submission) is None
    body = client.get(
        f"/api/submissions/{submission.id}/triage", headers=sign_in("constance")
    ).json()
    offered = [e for e in body["enterable"] if e["path"].endswith(".expiring_premium")]
    coverage = submission.requested_coverage or {}
    assert {e["path"] for e in offered} == {
        f"coverage.{x}.expiring_premium"
        for x in submission.lines
        if not (coverage.get(x) or {}).get("expiring_premium")
    }
    assert offered and all(e["may_be_estimated"] for e in offered)
    # An underwriter it is not assigned to is not offered it.
    theirs = client.get(
        f"/api/submissions/{submission.id}/triage", headers=sign_in("tobias")
    ).json()
    if submission.assigned_underwriter_id is None:
        assert not [e for e in theirs["enterable"] if e["path"].endswith(".expiring_premium")]
    # The review screen names each premium's line.
    held = client.get(
        f"/api/submissions/{submission.id}/facts", headers=sign_in("constance")
    ).json()
    premiums = [f for f in held["facts"] if f["field"].endswith(".expiring_premium")]
    assert all(
        f["label"].endswith(": expiring premium") and f["label"] != "Expiring premium"
        for f in premiums
    )


def test_confirming_a_second_colour_is_refused_and_so_is_submitting_one(
    db: Session, person: Person
) -> None:
    from app.enums import RuleOutcome, RuleSubject
    from app.models import Rule
    from app.rules import versions
    from app.rules.check import RuleRefused

    version = _playbook_draft(db, person)
    owner = person(RoleKey.CONFIGURATION_OWNER)
    note = db.scalars(
        select(GuideNote).where(
            GuideNote.version_id == version.id,
            GuideNote.kind == GuideNoteKind.LOOK_FOR,
            GuideNote.passage_id.is_not(None),
        )
    ).first()
    assert note is not None
    # A model drafted a green rule on a red "look for"'s passage, past the form's check.
    green = Rule(
        organisation_id=version.organisation_id,
        version_id=version.id,
        passage_id=note.passage_id,
        ordinal=999,
        name="A good sign",
        rule_set="Playbook",
        applies_to=RuleSubject.LINE,
        line="general_liability",
        conditions=[{"field": "claims_5y_count", "is": "less_than", "value": 1}],
        outcome=RuleOutcome.PREFER,
        message="No claims",
        origin=RuleOrigin.DRAFTED,
        decision=Decision.UNDECIDED,
    )
    db.add(green)
    db.flush()
    with pytest.raises(RuleRefused, match="a passage has one colour"):
        versions.decide_rule(db, owner, green, Decision.CONFIRMED)
    with pytest.raises(versions.NotALookFor, match="cannot be confirmed"):
        versions.decide_note(db, owner, note, Decision.CONFIRMED)
    assert any("both a red and a green flag" in b for b in versions.blockers(db, version))
    versions.decide_rule(db, owner, green, Decision.REJECTED)
    assert not any("both a red and a green flag" in b for b in versions.blockers(db, version))


def test_a_replay_certifies_the_numbers_it_ran_with(db: Session, person: Person) -> None:
    """The draft changed between asking for the replay and running it: what ran is what
    is certified, so the changed draft is the one that may be submitted."""
    owner = person(RoleKey.CONFIGURATION_OWNER)
    draft = score_settings.create_draft(db, owner)
    run_row = replay.start(
        db,
        owner,
        owner.organisation_id,
        {ConfigKind.SCORE_SETTINGS.value: str(draft.id)},
        ReplayScope.CLOSED_HISTORY,
    )
    held = score_settings.settings_of(db, draft)
    assert held is not None
    score_settings.edit_draft(db, owner, draft, {**held.values(), "points_prefer": Decimal(12)})
    replay.execute(db, run_row)
    approval.submit(db, owner, draft)
    assert draft.status == VersionStatus.SUBMITTED


def test_a_renewal_comparison_leaves_out_the_expiring_premium(db: Session, person: Person) -> None:
    from app import facts
    from app.clearance import renewal

    later = _two_lines(db, person)
    earlier = next(
        s
        for s in db.scalars(
            select(Submission)
            .where(Submission.stage == Stage.TRIAGED, Submission.id != later.id)
            .order_by(Submission.reference)
        )
        if set(later.lines) <= set(s.lines)
        and not any(
            ((s.requested_coverage or {}).get(line) or {}).get("expiring_premium")
            for line in s.lines
        )
    )
    manager = person(RoleKey.UNDERWRITING_MANAGER)
    line = later.lines[0]
    facts.enter_value(db, earlier, f"coverage.{line}.expiring_premium", "30000", manager)
    facts.enter_value(db, later, f"coverage.{line}.expiring_premium", "90000", manager)
    db.flush()
    comparison = renewal.compare(db, later, earlier)
    assert [
        r.field for r in comparison.values if r.field.startswith("submission.requested_coverage.")
    ]
    assert not [r for r in comparison.values if r.field.endswith(".expiring_premium")]
    assert not [f for f in renewal.largest(comparison, count=99) if "expiring_premium" in f]


def test_a_reading_counts_for_the_version_it_was_read_under_whatever_came_after(
    db: Session,
) -> None:
    """A file read under one playbook version, then under the next, is still read for the
    first: a score kept under it, or replayed under it, says so."""
    from types import SimpleNamespace

    from app import activity
    from app.guide import spotting
    from app.triage import score

    submission = db.scalars(select(Submission).order_by(Submission.reference)).first()
    assert submission is not None
    first, second = uuid.uuid4(), uuid.uuid4()
    for version in (first, second):
        activity.record(
            db,
            organisation_id=submission.organisation_id,
            action=spotting.READ,
            subject_type="submission",
            subject_id=submission.id,
            submission_id=submission.id,
            summary="Read for the playbook",
            actor_type=ActorType.SYSTEM,
            actor_label="test",
            details={"version_id": str(version)},
        )
    db.flush()
    under_first = cast(Any, SimpleNamespace(version=SimpleNamespace(id=first, number=1)))
    unread = cast(Any, SimpleNamespace(version=SimpleNamespace(id=uuid.uuid4(), number=3)))
    assert (score._reading(db, submission, under_first) or {}).get("version") == 1
    assert score._reading(db, submission, unread) is None
    with score.caching():
        assert (score._reading(db, submission, under_first) or {}).get("version") == 1
        assert score._reading(db, submission, unread) is None


def test_a_replay_s_changes_are_those_its_own_counts_compare(db: Session, person: Person) -> None:
    """Against kept scores of the earlier structure, only the order and the state are set
    beside the replay, never the tier words; with nothing to compare, nothing is a change
    and the order is the replayed one (20.4)."""
    from app.triage import shapes

    earlier = _structure_1_world(db, person)
    org = earlier.organisation_id
    words = {
        Tier.PREFERRED: Tier.ATTRACTIVE,
        Tier.CONSIDERED: Tier.CAUTION,
        Tier.NA: Tier.CAUTION,
        Tier.UNDESIRABLE: Tier.ADVERSE,
    }
    for kept_score in db.scalars(
        select(Score).where(Score.organisation_id == org, Score.is_current.is_(True))
    ):
        kept_score.structure = 1
        kept_score.tier = words.get(kept_score.tier, Tier.NONE)
    db.flush()
    owner = person(RoleKey.CONFIGURATION_OWNER)
    chosen = {ConfigKind.SCORE_SETTINGS.value: str(score_settings.create_draft(db, owner).id)}

    kept = replay.execute(db, replay.start(db, owner, org, chosen, ReplayScope.OPEN_BOOK))
    assert kept.counts["compared_with"] == "kept"
    every = shapes.replay_page(db, kept, "reference", "asc", False, 1, 10_000).items
    changes = shapes.replay_page(db, kept, "reference", "asc", True, 1, 10_000).items
    in_order = {
        i.submission_id
        for i in every
        if i.rank == i.current_rank and str(i.state) == i.current_state
    }
    assert {i.submission_id for i in changes} == {i.submission_id for i in every} - in_order
    assert any(i.submission_id in in_order and str(i.tier) != i.current_tier for i in every)

    alone = replay.execute(db, replay.start(db, owner, org, chosen, ReplayScope.CLOSED_HISTORY))
    assert alone.counts["compared_with"] == "nothing"
    page = shapes.replay_page(db, alone, "moved", "desc", True, 1, 10_000)
    assert page.total == alone.counts["submissions"]
    assert [i.rank for i in page.items] == sorted((i.rank for i in page.items), reverse=True)
