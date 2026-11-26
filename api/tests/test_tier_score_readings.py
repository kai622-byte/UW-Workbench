"""The three readings apart (depth contract section 20): the tier's average and its weights,
the score settings of structure 2 and their check, triage waiting on settings of the
earlier structure, a kept score shown as kept, the first replay of structure 2 against
kept scores, and the colour of a playbook "look for" from the configuration owner to the
flag it raises. The tiers, the flag score and the components from a table of cases are in
`test_score.py`."""

from __future__ import annotations

import io
import random
from collections.abc import Callable, Iterator
from decimal import Decimal
from typing import Any

import pytest
from app import approval
from app.enums import (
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


# -- the score settings (T15 to T17) -----------------------------------------------------------


def _values(**changes: Any) -> dict[str, Any]:
    values = {**score_settings.FIRST, **changes}
    return values


def _components(**on: int) -> list[dict[str, Any]]:
    return [
        {"key": key, "on": key in on, "weight": on.get(key, 0)}
        for key in ("flags", "hit_ratio", "winnability", "profitability")
    ]


@pytest.mark.parametrize(
    ("components", "problem"),
    [
        (_components(hit_ratio=100), "the flag score is always ticked"),
        (_components(flags=0), "the flag score needs a weight above zero"),
        (_components(flags=50, winnability=50), "winnability is not available yet"),
        (_components(flags=50, profitability=50), "profitability is not available yet"),
        (
            _components(flags=40, hit_ratio=30, winnability=30),
            "the hit ratio and winnability cannot both be ticked",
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
        ("winnability", False, Decimal(0)),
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
    values = score_settings.FIRST_STRUCTURE_1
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
        "is of the earlier structure: start a new version, which takes the components and the "
        "tier values"
    )
    # A draft started from it is of structure 2, with the numbers both structures hold.
    draft = score_settings.create_draft(db, person(RoleKey.CONFIGURATION_OWNER))
    started = score_settings.settings_of(db, draft)
    assert started is not None and started.structure == 2
    assert (started.points_flag, started.hit_ratio_min_quotes) == (Decimal(12), 8)
    assert started.tier_values == VALUES
    assert approval.READY[ConfigKind.SCORE_SETTINGS](db, draft) == []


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
    assert body["tier"] is None and body["winnability"] is None and body["flags"] is None
    assert body["score"]["factors"][0]["key"] == "appetite"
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
    assert (row["structure"], row["line_tiers"], row["winnability"]) == (1, [], None)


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

    approval.submit(db, owner, draft, "The first settings of structure 2")
    with pytest.raises(approval.ApprovalRefused):
        approval.approve(db, owner, draft)
    approval.approve(db, person(RoleKey.CONFIGURATION_APPROVER), draft)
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
    if note is not None:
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


def test_the_queue_says_when_a_file_has_not_been_read_for_the_playbook(
    client: TestClient, sign_in: SignIn
) -> None:
    rows = client.get(
        "/api/submissions", headers=sign_in("priya"), params={"tab": "to_work", "page_size": 200}
    ).json()["items"]
    scored = [r for r in rows if r["structure"] == 2]
    assert scored
    # The seed approves a playbook, so every scored row says whether it was read.
    assert {r["flags_read"] for r in scored} <= {True, False}
    assert any(r["flags_read"] is False for r in scored)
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
