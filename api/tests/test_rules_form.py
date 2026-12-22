"""The rules table, a rule by hand, and fields the CUO adds."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.enums import ConfigKind, EvaluationTrigger, RuleResultKind, Stage, VersionStatus
from app.models import ConfigVersion, Rule, RuleEvaluation, RuleResult, Submission
from app.rules.evaluate import evaluate
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from uw_synth.inputs import APPETITE_RULES

SignIn = Callable[[str], dict[str, str]]

OLD_BUILDINGS: dict[str, Any] = {
    "name": "Old buildings",
    "rule_set": "My rules",
    "applies_to": "building",
    "line": "property",
    "conditions": [{"field": "year_built", "is": "less_than", "value": 1950}],
    "outcome": "consider",
    "message": "Built before 1950",
    "points": None,
}


def _draft(client: TestClient, owner: dict[str, str]) -> str:
    response = client.post(
        "/api/config/versions/load",
        headers=owner,
        data={"kind": "appetite_rules"},
        files={"file": ("appetite-rules.xlsx", APPETITE_RULES.read_bytes())},
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def _current(db: Session) -> ConfigVersion:
    return db.scalars(
        select(ConfigVersion).where(
            ConfigVersion.kind == ConfigKind.APPETITE_RULES,
            ConfigVersion.status == VersionStatus.APPROVED,
        )
    ).one()


def test_a_rule_by_hand_is_worded_and_takes_no_points(client: TestClient, sign_in: SignIn) -> None:
    owner = sign_in("margarethe")
    vid = _draft(client, owner)
    response = client.post(f"/api/config/versions/{vid}/rules", headers=owner, json=OLD_BUILDINGS)
    assert response.status_code == 201, response.text
    rule = response.json()
    assert (rule["origin"], rule["decision"], rule["points"]) == ("manual", "undecided", None)
    assert rule["wording"] == (
        "On any building (property), when the year built is less than 1950: Considered."
    )
    # An appetite rule gives a tier, never points, and never a flag (depth contract T2, T3).
    refused = client.post(
        f"/api/config/versions/{vid}/rules",
        headers=owner,
        json={**OLD_BUILDINGS, "outcome": "flag", "points": "12"},
    )
    assert refused.status_code == 422
    assert refused.json()["detail"] == (
        "The rule cannot be taken: an appetite rules version cannot hold a flag rule; an "
        "appetite rule gives a tier, not points."
    )
    # Edit it; remove it.
    changed = client.put(
        f"/api/config/rules/{rule['id']}",
        headers=owner,
        json={**OLD_BUILDINGS, "outcome": "decline", "points": None},
    ).json()
    assert changed["edited"] is True and changed["outcome"] == "decline"
    assert client.delete(f"/api/config/rules/{rule['id']}", headers=owner).status_code == 204


def test_a_rule_by_hand_is_validated_like_a_loaded_one(client: TestClient, sign_in: SignIn) -> None:
    owner = sign_in("margarethe")
    vid = _draft(client, owner)
    bad = {
        **OLD_BUILDINGS,
        "conditions": [
            {"field": "year_built", "is": "is_one_of", "value": [1950]},
            {"field": "limit_requested", "is": "greater_than", "value": "1"},
        ],
    }
    response = client.post(f"/api/config/versions/{vid}/rules", headers=owner, json=bad)
    assert response.status_code == 422
    assert response.json()["detail"] == (
        "The rule cannot be taken: condition 1: Year built cannot be compared with is one of; "
        "condition 2: Limit requested cannot be tested by a rule on building."
    )


def test_only_a_draft_changes(client: TestClient, sign_in: SignIn, db: Session) -> None:
    owner = sign_in("margarethe")
    current = _current(db)
    response = client.post(
        f"/api/config/versions/{current.id}/rules", headers=owner, json=OLD_BUILDINGS
    )
    assert response.status_code == 409


def test_the_rules_table_searches_filters_and_counts_firing(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    current = _current(db)
    # Run the current rules on a few seeded submissions, as triage would, twice: only
    # the current run counts.
    book = db.scalars(select(Submission).where(Submission.stage == Stage.EXTRACTED).limit(5)).all()
    for submission in book:
        evaluate(db, submission, current, EvaluationTrigger.TRIAGE)
        evaluate(db, submission, current, EvaluationTrigger.RESCORE)
    db.flush()
    # Triage's seed step ran them on the triaged book too: every current run counts.
    expected: dict[str, int] = {}
    for result in db.scalars(
        select(RuleResult)
        .join(RuleEvaluation, RuleEvaluation.id == RuleResult.evaluation_id)
        .where(RuleEvaluation.version_id == current.id, RuleEvaluation.is_current.is_(True))
    ):
        if result.result == RuleResultKind.FIRED:
            expected[str(result.rule_id)] = expected.get(str(result.rule_id), 0) + 1
    assert expected, "the seeded book should fire some rule"
    reader = sign_in("constance")
    page = client.get(
        f"/api/config/versions/{current.id}/rules", headers=reader, params={"page_size": 500}
    ).json()
    assert page["total"] == 90 and page["sets"] == ["Appetite grid", "Class commentary"]
    assert {r["id"]: r["fired_on"] for r in page["items"] if r["fired_on"]} == expected

    hvac = client.get(
        f"/api/config/versions/{current.id}/rules",
        headers=reader,
        params={"q": "hvac", "outcome": "decline"},
    ).json()
    assert hvac["total"] >= 1
    assert all("HVAC" in r["name"] and r["outcome"] == "decline" for r in hvac["items"])
    by_line = client.get(
        f"/api/config/versions/{current.id}/rules",
        headers=reader,
        params={"line": "property", "sort": "name", "order": "desc"},
    ).json()
    names = [r["name"] for r in by_line["items"]]
    assert names == sorted(names, key=str.casefold, reverse=True) and len(names) == 15

    # A draft shows no count.
    draft = _draft(client, sign_in("margarethe"))
    items = client.get(f"/api/config/versions/{draft}/rules", headers=reader).json()["items"]
    assert {r["fired_on"] for r in items} == {None}


def test_rules_that_tie_in_the_sort_keep_the_versions_order_from_page_to_page(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    """An export reads the rules a page at a time. Rules with the same value in the sorted
    column must come in one order on every request, or a rule changed between two pages
    is written twice and another not at all."""
    current = _current(db)
    reader = sign_in("constance")

    def listed(**params: Any) -> list[dict[str, Any]]:
        response = client.get(
            f"/api/config/versions/{current.id}/rules",
            headers=reader,
            params={"sort": "rule_set", "page_size": 500, **params},
        )
        assert response.status_code == 200, response.text
        items: list[dict[str, Any]] = response.json()["items"]
        return items

    before = [r["id"] for r in listed()]
    # A changed row is a new row to the database, which may hand it back in another place.
    for rule in db.scalars(
        select(Rule).where(Rule.version_id == current.id).order_by(Rule.ordinal).limit(3)
    ):
        rule.message = f"{rule.message} "
    db.flush()
    db.expire_all()

    after = listed()
    assert [r["id"] for r in after] == before
    # The many rules of one set stand in the version's own order, whichever way the sort runs.
    assert [(r["rule_set"], r["ordinal"]) for r in after] == sorted(
        (r["rule_set"], r["ordinal"]) for r in after
    )
    down = listed(order="desc")
    for rule_set in {r["rule_set"] for r in down}:
        ordinals = [r["ordinal"] for r in down if r["rule_set"] == rule_set]
        assert ordinals == sorted(ordinals)
    # Two pages hold every rule once.
    pages = listed(page_size=45) + listed(page_size=45, page=2)
    assert sorted(r["id"] for r in pages) == sorted(before) and len(before) == 90


def test_an_added_field_is_offered_to_rules_and_cannot_be_retired_in_use(
    client: TestClient, sign_in: SignIn
) -> None:
    owner, approver = sign_in("margarethe"), sign_in("silas")
    made = client.post(
        "/api/config/fields",
        headers=owner,
        json={
            "key": "liquor_share",
            "label": "Share of sales from liquor",
            "type": "number",
            "scope": "submission",
        },
    ).json()
    assert made["status"] == "active"
    catalogue = client.get("/api/config/catalogue", headers=owner).json()
    offered = {f["key"]: f for f in catalogue["fields"]}
    assert offered["custom.liquor_share"]["comparisons"] == [
        "equals",
        "is_not",
        "greater_than",
        "less_than",
        "is_missing",
    ]

    vid = _draft(client, owner)
    rule = client.post(
        f"/api/config/versions/{vid}/rules",
        headers=owner,
        json={
            "name": "Liquor",
            "rule_set": "My rules",
            "applies_to": "submission",
            "conditions": [{"field": "custom.liquor_share", "is": "greater_than", "value": "50"}],
            "outcome": "consider",
            "message": "Mostly liquor",
        },
    ).json()
    assert rule["wording"] == "When the share of sales from liquor is more than 50: Considered."
    client.post(
        f"/api/config/versions/{vid}/decide-all", headers=owner, json={"decision": "confirmed"}
    )
    submitted = client.post(f"/api/config/versions/{vid}/submit", headers=owner, json={})
    client.post(
        f"/api/config/versions/{vid}/approve",
        headers=approver,
        json={"round": submitted.json()["approvals"][-1]["round"]},
    )

    refused = client.post(f"/api/config/fields/{made['id']}/retire", headers=owner)
    assert refused.status_code == 409 and "Liquor" in refused.json()["detail"]
    renamed = client.put(
        f"/api/config/fields/{made['id']}", headers=owner, json={"label": "Liquor share of sales"}
    ).json()
    assert renamed["label"] == "Liquor share of sales"


def test_a_field_of_choices_needs_its_choices(client: TestClient, sign_in: SignIn) -> None:
    owner = sign_in("margarethe")
    response = client.post(
        "/api/config/fields",
        headers=owner,
        json={
            "key": "kitchen",
            "label": "Kitchen",
            "type": "choice",
            "choices": ["open"],
            "scope": "line",
            "line": "property",
        },
    )
    assert response.status_code == 422


def test_editing_a_loaded_rule_keeps_its_passage(client: TestClient, sign_in: SignIn) -> None:
    owner = sign_in("margarethe")
    vid = _draft(client, owner)
    first = client.get(f"/api/config/versions/{vid}/rules", headers=owner).json()["items"][0]
    assert first["passage_id"]
    keys = ("name", "rule_set", "applies_to", "line", "conditions", "outcome", "passage_id")
    body = {key: first[key] for key in keys}
    edited = client.put(
        f"/api/config/rules/{first['id']}",
        headers=owner,
        json={**body, "message": "Changed", "points": None},
    ).json()
    assert edited["passage_id"] == first["passage_id"] and edited["edited"] is True


def test_another_organisations_version_is_not_found(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    import uuid

    from app.models import Organisation

    other = Organisation(id=uuid.uuid4(), name="Elsewhere Mutual (synthetic)", slug="elsewhere")
    db.add(other)
    db.flush()
    stranger = ConfigVersion(
        organisation_id=other.id,
        kind=ConfigKind.APPETITE_RULES,
        number=1,
        status=VersionStatus.DRAFT,
        origin="manual",
    )
    db.add(stranger)
    db.flush()
    owner = sign_in("margarethe")
    assert client.get(f"/api/config/versions/{stranger.id}", headers=owner).status_code == 404
    discard = client.post(f"/api/config/versions/{stranger.id}/discard", headers=owner)
    assert discard.status_code == 404


def test_answers_are_never_cached(client: TestClient, sign_in: SignIn) -> None:
    response = client.get("/api/config/versions", headers=sign_in("margarethe"))
    assert response.headers["cache-control"] == "no-store"
