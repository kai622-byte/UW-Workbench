from __future__ import annotations

import uuid
from collections import Counter
from collections.abc import Callable
from typing import Any

import pytest
from app import clock
from app.enums import Stage
from app.models import IngestionDelivery, Organisation, Submission
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from uw_synth import Dataset

SignIn = Callable[[str], dict[str, str]]

# The open book: the 56 seeded submissions (50, the two wholesale cases generator 0.6.0
# plants after them and the four clearance cases of 0.6.1) and the 5 the seed delivered
# (one in each line, numbered after them).
OPEN_BOOK = 61


def _queue(client: TestClient, headers: dict[str, str], **params: Any) -> dict[str, Any]:
    # The open book (references "SUB-"), wherever triage's seed step left each one.
    # (Without the search the queue also lists the 600 closed submissions of the history.)
    params.setdefault("q", "SUB-")
    response = client.get("/api/submissions", headers=headers, params=params)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _first(client: TestClient, headers: dict[str, str], **params: Any) -> dict[str, Any]:
    item: dict[str, Any] = _queue(client, headers, **params)["items"][0]
    return item


def test_queue_lists_the_open_book(client: TestClient, sign_in: SignIn) -> None:
    page = _queue(client, sign_in("priya"), page_size=OPEN_BOOK)
    assert page["total"] == OPEN_BOOK
    assert len(page["items"]) == OPEN_BOOK
    row = page["items"][0]
    assert set(row) == {
        "id", "reference", "version", "insured", "broker", "lines", "effective_date", "stage",
        "stage_label", "stage_entered_at", "received_at", "assigned_underwriter",
        "waiting_on_broker_since", "waiting_reason", "is_renewal", "simulated", "sic_code",
        "office", "industry_type", "industry_missing", "score", "score_state", "tier", "reasons",
        "structure", "line_tiers", "likelihood_to_bind", "likelihood_to_bind_words", "score_label",
    }  # fmt: skip
    # Triage's seed step scored every cleared submission; one not yet
    # cleared has no score. The seed approves the expected appetite rules,
    # so each row has an industry type or says why it has none.
    rows = page["items"]
    for r in rows:
        scored = r["stage"] not in ("received", "extracted")
        assert (r["score_state"] is not None) is scored, r["reference"]
        assert (r["score"] is not None) is (r["score_state"] == "scored"), r["reference"]
        assert bool(r["reasons"]) is scored, r["reference"]
    assert all((r["industry_type"] is None) != (r["industry_missing"] is None) for r in rows)
    assert {r["industry_missing"] for r in rows} <= {None, "no_sic_code", "not_in_mapping"}
    assert any(r["industry_type"] for r in rows)


def test_default_order_is_longest_in_stage_first(client: TestClient, sign_in: SignIn) -> None:
    entered = [row["stage_entered_at"] for row in _queue(client, sign_in("priya"))["items"]]
    assert entered == sorted(entered)


@pytest.mark.parametrize("sort", ["reference", "insured", "broker", "effective_date"])
def test_sorting(client: TestClient, sign_in: SignIn, sort: str) -> None:
    def key(row: dict[str, Any]) -> str:
        value = row[sort]
        text = (
            value["legal_name" if sort == "insured" else "name"]
            if isinstance(value, dict)
            else value
        )
        return str(text).lower()

    headers = sign_in("priya")
    ascending = [key(r) for r in _queue(client, headers, sort=sort, order="asc")["items"]]
    descending = [key(r) for r in _queue(client, headers, sort=sort, order="desc")["items"]]
    assert ascending == sorted(ascending)
    assert descending == sorted(descending, reverse=True)


def test_sorting_by_stage_follows_the_pipeline(client: TestClient, sign_in: SignIn) -> None:
    stages = [
        r["stage"]
        for r in _queue(client, sign_in("priya"), sort="stage", order="asc", page_size=OPEN_BOOK)[
            "items"
        ]
    ]
    order = [s.value for s in Stage]
    assert stages == sorted(stages, key=order.index)
    # The seeded open book runs from "received" to the ends the seed steps recorded
    # (the hand-off's seed step records a withdrawal after the hand-off).
    assert stages[0] == "received" and stages[-1] == "withdrawn"


def test_filters(client: TestClient, sign_in: SignIn, dataset: Dataset, db: Session) -> None:
    headers = sign_in("priya")
    filters = client.get("/api/submissions/filters", headers=headers).json()
    # The open book and the closed history.
    assert sum(s["count"] for s in filters["stages"]) == OPEN_BOOK + len(dataset.history)
    assert len(filters["underwriters"]) == 3

    extracted = _queue(client, headers, stage="extracted")
    assert extracted["total"] == next(
        s["count"] for s in filters["stages"] if s["stage"] == "extracted"
    )
    assert {r["stage"] for r in extracted["items"]} == {"extracted"}

    two_stages = _queue(client, headers, stage=["received", "extracted"])
    assert {r["stage"] for r in two_stages["items"]} == {"received", "extracted"}

    property_rows = _queue(client, headers, line="property")
    delivered = db.scalars(
        select(Submission).where(Submission.id.in_(select(IngestionDelivery.submission_id)))
    ).all()
    assert property_rows["total"] == sum("property" in s.lines for s in dataset.submissions) + sum(
        "property" in s.lines for s in delivered
    )
    assert all("property" in r["lines"] for r in property_rows["items"])

    broker = filters["brokers"][0]
    by_broker = _queue(client, headers, broker_id=broker["id"])
    assert by_broker["total"] > 0
    assert {r["broker"]["id"] for r in by_broker["items"]} == {broker["id"]}

    underwriter = filters["underwriters"][0]
    mine = _queue(client, headers, underwriter_id=underwriter["id"])
    assert all(r["assigned_underwriter"]["id"] == underwriter["id"] for r in mine["items"])

    unassigned = _queue(client, headers, unassigned=True)
    assert unassigned["total"] > 0
    assert all(r["assigned_underwriter"] is None for r in unassigned["items"])

    name = dataset.insureds[0].legal_name
    found = _queue(client, headers, q=name.split(" ")[0].lower())
    assert name in [r["insured"]["legal_name"] for r in found["items"]]

    combined = _queue(client, headers, stage="extracted", line="property", page_size=5)
    assert len(combined["items"]) <= 5
    assert all(r["stage"] == "extracted" and "property" in r["lines"] for r in combined["items"])


def test_paging(client: TestClient, sign_in: SignIn, db: Session, dataset: Dataset) -> None:
    headers = sign_in("priya")
    pages = -(-OPEN_BOOK // 20)
    first = _queue(client, headers, sort="reference", order="asc", page_size=20)
    last = _queue(client, headers, sort="reference", order="asc", page_size=20, page=pages)
    assert [len(first["items"]), len(last["items"])] == [20, OPEN_BOOK - 20 * (pages - 1)]
    # The deliveries are numbered in the office year they arrived, which can differ
    # from the year of the generated submissions.
    expected = [s.reference for s in dataset.submissions]
    counts = Counter({dataset.as_of.year: len(expected)})
    office = clock.zone(db, db.scalars(select(Organisation)).one())
    for received in db.scalars(select(IngestionDelivery.received_at)):
        year = received.astimezone(office).year
        counts[year] += 1
        expected.append(f"SUB-{year}-{counts[year]:05d}")
    expected.sort()
    assert len(expected) == OPEN_BOOK
    assert [item["reference"] for item in first["items"]] == expected[:20]
    assert [item["reference"] for item in last["items"]] == expected[20 * (pages - 1) :]


def test_detail_matches_the_ground_truth(
    client: TestClient, sign_in: SignIn, dataset: Dataset
) -> None:
    truth = next(s for s in dataset.submissions if "property" in s.lines and s.losses)
    body = client.get(f"/api/submissions/{truth.id}", headers=sign_in("priya")).json()
    assert body["reference"] == truth.reference
    assert body["originating_email"]["subject"] == truth.email.subject
    assert len(body["locations"]) == len(truth.locations)
    assert len(body["losses"]) == len(truth.losses)
    building = body["locations"][0]["buildings"][0]
    expected = truth.locations[0].buildings[0]
    assert building["construction_type"] == expected.construction_type
    assert float(building["building_value"]) == float(expected.building_value)
    tiv = sum(
        b.building_value + b.contents_value + b.business_income_value
        for loc in truth.locations
        for b in loc.buildings
    )
    assert float(body["total_insured_value"]) == float(tiv)
    assert float(body["known_insured_value"]) == float(tiv)
    assert sum(body["fact_counts"].values()) > 0


def test_manager_assigns_and_the_log_records_it(client: TestClient, sign_in: SignIn) -> None:
    manager = sign_in("constance")
    row = _first(client, manager, unassigned=True)
    base = f"/api/submissions/{row['id']}"
    before = client.get(f"{base}/activity", headers=manager).json()
    underwriters = client.get("/api/submissions/filters", headers=manager).json()["underwriters"]

    body = client.post(
        f"{base}/assign", headers=manager, json={"underwriter_id": underwriters[0]["id"]}
    ).json()
    assert body["assigned_underwriter"]["id"] == underwriters[0]["id"]

    client.post(f"{base}/assign", headers=manager, json={"underwriter_id": underwriters[1]["id"]})
    client.post(f"{base}/assign", headers=manager, json={"underwriter_id": None})

    after = client.get(f"{base}/activity", headers=manager).json()
    new = after[: len(after) - len(before)]
    assert [e["action"] for e in reversed(new)] == [
        "submission.assigned",
        "submission.assigned",
        "submission.unassigned",
    ]
    assert {e["actor_name"] for e in new} == {"Constance Achterberg"}
    assert (
        new[1]["summary"]
        == f"Reassigned from {underwriters[0]['name']} to {underwriters[1]['name']}"
    )
    assert after[len(new) :] == before  # earlier history is untouched


def test_assigning_to_a_non_underwriter_is_refused(client: TestClient, sign_in: SignIn) -> None:
    manager = sign_in("constance")
    row = _first(client, manager)
    me = client.get("/api/me", headers=manager).json()
    response = client.post(
        f"/api/submissions/{row['id']}/assign", headers=manager, json={"underwriter_id": me["id"]}
    )
    assert response.status_code == 422


def test_notes_appear_in_the_activity_log(client: TestClient, sign_in: SignIn) -> None:
    headers = sign_in("dexter")
    row = _first(client, headers)
    base = f"/api/submissions/{row['id']}"
    created = client.post(f"{base}/notes", headers=headers, json={"text": "  Chased the broker.  "})
    assert created.status_code == 201
    latest = client.get(f"{base}/activity", headers=headers).json()[0]
    assert latest["action"] == "submission.note_added"
    assert latest["details"]["note"] == "Chased the broker."
    assert latest["actor_name"] == "Dexter Lindgren"
    assert client.post(f"{base}/notes", headers=headers, json={"text": ""}).status_code == 422


def test_another_organisations_submission_is_invisible(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    headers = sign_in("constance")
    row = _first(client, headers)
    other = Organisation(name="Second tenant", slug="second-tenant")
    db.add(other)
    db.flush()
    submission = db.get_one(Submission, uuid.UUID(row["id"]))
    # Move the insured, broker and submission to the other tenant.
    submission.organisation_id = other.id
    db.flush()

    assert client.get(f"/api/submissions/{row['id']}", headers=headers).status_code == 404
    assert client.get(f"/api/submissions/{row['id']}/overview", headers=headers).status_code == 404
    assert client.get(f"/api/submissions/{row['id']}/activity", headers=headers).status_code == 404
    response = client.post(
        f"/api/submissions/{row['id']}/notes", headers=headers, json={"text": "x"}
    )
    assert response.status_code == 404
    assert _queue(client, headers)["total"] == OPEN_BOOK - 1
    assert (
        db.scalar(select(Submission.organisation_id).where(Submission.id == submission.id))
        == other.id
    )


def test_unknown_submission_is_404(client: TestClient, sign_in: SignIn) -> None:
    response = client.get(f"/api/submissions/{uuid.uuid4()}", headers=sign_in("priya"))
    assert response.status_code == 404


def test_an_unknown_building_value_makes_the_total_unknown(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    """Contract decision P31: a missing value is never added as zero."""
    from app.models import Building, Location

    building = db.scalars(select(Building).join(Location)).first()
    assert building is not None
    known = building.known_insured_value - (building.contents_value or 0)
    building.contents_value = None
    db.flush()
    submission_id = db.get_one(Location, building.location_id).submission_id
    body = client.get(f"/api/submissions/{submission_id}", headers=sign_in("priya")).json()
    assert body["total_insured_value"] is None
    assert float(body["known_insured_value"]) >= float(known)
    shown = next(
        b for loc in body["locations"] for b in loc["buildings"] if b["id"] == str(building.id)
    )
    assert shown["total_insured_value"] is None
    assert float(shown["known_insured_value"]) == float(known)


def test_a_submission_without_buildings_has_no_insured_value(
    client: TestClient, sign_in: SignIn, db: Session
) -> None:
    from app.models import Location
    from sqlalchemy import delete

    submission = db.scalars(select(Submission)).first()
    assert submission is not None
    db.execute(delete(Location).where(Location.submission_id == submission.id))
    db.flush()
    body = client.get(f"/api/submissions/{submission.id}", headers=sign_in("priya")).json()
    assert body["total_insured_value"] is None
    assert body["known_insured_value"] == "0"


def test_overview_matches_the_individual_readers_and_guards_changes(
    client: TestClient, sign_in: SignIn
) -> None:
    headers = sign_in("constance")
    item = _first(client, headers, stage="triaged")
    path = f"/api/submissions/{item['id']}"
    response = client.get(f"{path}/overview", headers=headers)
    assert response.status_code == 200, response.text
    view = response.json()
    for key, suffix in {
        "submission": "",
        "waiting": "/waiting-on",
        "findings": "/findings",
        "triage": "/triage",
        "key_figures": "/key-figures",
    }.items():
        assert view[key] == client.get(path + suffix, headers=headers).json()
    version = str(view["submission"]["version"])
    guarded = {**headers, "X-Submission-Version": version}
    assert client.post(f"{path}/triage/rescore", headers=guarded).status_code == 200
    stale = client.post(f"{path}/triage/rescore", headers=guarded)
    assert stale.status_code == 409
    assert stale.json()["code"] == "file_changed"
