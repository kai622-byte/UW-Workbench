"""The records on the review page and what an underwriter agent reads of them."""

from __future__ import annotations

import json
from datetime import timedelta
from itertools import groupby
from typing import Any
from uuid import UUID

import pytest
from app.agent import tools
from app.enums import RoleKey, Stage
from app.models import Fact, Submission, VehicleGroup
from sqlalchemy import event, func, select
from test_after_a_deletion import ALDER, Office, office  # noqa: F401
from test_agent_bounds import context, every_page, person, run_row
from test_ingestion import _post, _small, _submission, key  # noqa: F401

GL, AUTO = "general_liability", "commercial_auto"


def _delivered(desk: Office, sender_key: str, **tables: list[dict[str, Any]]) -> Submission:
    assert desk.sender and desk.sender.email
    values: list[dict[str, Any]] = [
        {"path": "insured.legal_name", "value": ALDER},
        {"path": "submission.lines", "value": [GL, AUTO]},
    ]
    for group, records in tables.items():
        for i, record in enumerate(records):
            for field, value in record.items():
                values.append({"path": f"{group}[{i}].{field}", "value": value})
    body = _small("review", desk.sender.email, values)
    result = _post(desk.client, sender_key, body).json()
    assert result["status"] == "processed", result
    return _submission(desk.db, result)


def test_the_agents_tools_answer_as_before(office: Office, key: str) -> None:  # noqa: F811
    s = _delivered(
        office,
        key,
        vehicles=[
            {"vehicle_type": "trucks", "count": 6, "radius": "local"},
            {"vehicle_type": "special", "count": 4},
        ],
    )
    s.attention = [
        {"code": "loss_run_not_by_line", "message": "No periods by line"},
        {"code": "carrier_differs", "message": "Two carriers"},
        {"code": "premium_unclear", "message": "Unclear"},
    ]
    db = office.db
    db.flush()
    ctx = context(db, run_row(db, s, person(db, RoleKey.UNDERWRITER)))
    pages = every_page(ctx, "get_facts", {"topic": "vehicles"})
    groups = [item for page in pages for item in json.loads(page)["items"]]
    assert {item["about"] for item in groups} == {"vehicle group"}
    assert [(item["field"], item["value"]) for item in groups] == [
        ("vehicle_group.vehicle_type", "trucks_tractors_trailers"),
        ("vehicle_group.vehicle_type", "special"),
        ("vehicle_group.radius", "local"),
        ("vehicle_group.count", 6),
        ("vehicle_group.count", 4),
    ]
    conflicts = json.loads(tools.call(ctx, "get_conflicts", {}).text)
    assert conflicts["conflicts"] == 2
    assert [(i["code"], i["message"]) for i in conflicts["items"]] == [
        ("loss_run_not_by_line", "No periods by line"),
        ("carrier_differs", "Two carriers"),
    ]


def _runs(desk: Office, submission: Submission, *kinds: str) -> list[tuple[str, str]]:
    facts = desk.page(submission, "/facts")["facts"]
    records = ((f["subject_id"], f["subject_label"]) for f in facts if f["subject_type"] in kinds)
    return [record for record, _ in groupby(records)]


def test_every_record_of_the_sample_book_has_a_heading_of_its_own(
    office: Office,  # noqa: F811
) -> None:
    many = (
        select(Fact.submission_id, func.count(func.distinct(Fact.subject_id)))
        .join(Submission, Submission.id == Fact.submission_id)
        .where(Fact.subject_type.in_(("loss_period", "vehicle_group")))
        .where(
            Submission.stage.in_([Stage.EXTRACTED, Stage.CLEARED, Stage.TRIAGED, Stage.IN_REVIEW])
        )
        .group_by(Fact.submission_id)
        .having(func.count(func.distinct(Fact.subject_id)) > 5)
        .order_by(Fact.submission_id)
    )
    found = office.db.execute(many).all()
    assert found
    for submission_id, count in found:
        submission = office.db.get_one(Submission, submission_id)
        runs = _runs(office, submission, "loss_period", "vehicle_group")
        assert len({record for record, _ in runs}) == count == len(runs), "a record is torn apart"
        assert len({heading for _, heading in runs}) == count, "two records read alike"


def _period(line: str, year: int) -> dict[str, Any]:
    return {"line": line, "period_start": f"{year}-02-21", "period_end": f"{year + 1}-02-21"}


def test_policy_periods_stand_by_line_from_the_oldest_on(office: Office, key: str) -> None:  # noqa: F811
    s = _delivered(
        office, key, loss_periods=[_period(GL, 2023), _period(AUTO, 2022), _period(GL, 2022)]
    )
    assert [heading for _, heading in _runs(office, s, "loss_period")] == [
        "Loss run, commercial auto, Feb 21, 2022 to Feb 21, 2023",
        "Loss run, general liability, Feb 21, 2022 to Feb 21, 2023",
        "Loss run, general liability, Feb 21, 2023 to Feb 21, 2024",
    ]


def test_a_corrected_date_is_in_the_heading_too(office: Office, key: str) -> None:  # noqa: F811
    s = _delivered(office, key, loss_periods=[_period(GL, 2022)])
    office.corrects(s, "period_end", "2023-03-01")
    assert [heading for _, heading in _runs(office, s, "loss_period")] == [
        "Loss run, general liability, Feb 21, 2022 to Mar 1, 2023"
    ]


def test_vehicle_groups_say_what_the_document_says(office: Office, key: str) -> None:  # noqa: F811
    local = {
        "vehicle_type": "trucks",
        "count": 6,
        "truck_size": "light",
        "radius": "local",
        "garaging_state": "OR",
    }
    s = _delivered(
        office,
        key,
        vehicles=[
            {"vehicle_type": "special", "count": 1},
            local | {"unit": "truck"},
            local | {"unit": "trailer"},
            {"vehicle_type": "trucks", "count": 4, "radius": "long_distance"},
            {"vehicle_type": "public", "count": 2},
            {"vehicle_type": "dealers_garages", "count": 3},
        ],
    )
    alike = "6 vehicles: trucks, tractors and trailers (light, local, OR)"
    assert sorted(heading for _, heading in _runs(office, s, "vehicle_group")) == [
        "1 vehicle: special types",
        "2 vehicles: public autos",
        "3 vehicles: auto dealers and garages",
        "4 vehicles: trucks, tractors and trailers (long distance)",
        f"{alike} (1 of 2)",
        f"{alike} (2 of 2)",
    ]


def test_a_record_that_a_person_typed_says_so(office: Office, key: str) -> None:  # noqa: F811
    s = _delivered(
        office, key, vehicles=[{"vehicle_type": "trucks", "count": 2, "radius": "local"}]
    )
    base = f"/api/submissions/{s.id}"
    typed = office.client.post(
        f"{base}/rows/vehicles",
        headers=office.headers,
        json={
            "values": {
                "vehicle_type": "special",
                "count": 3,
                "radius": "local",
                "garaging_state": "OR",
            }
        },
    )
    assert typed.status_code == 201, typed.text
    claim = office.client.post(
        f"{base}/claims", headers=office.headers, json={"claim_number": "4471-B", "line": GL}
    )
    assert claim.status_code == 200, claim.text
    counts = [f for f in office.page(s, "/facts")["facts"] if f["field"] == "count"]
    assert len(counts) == 2
    for fact in counts:
        done = office.client.post(
            f"/api/facts/{fact['id']}/override",
            headers=office.headers,
            json={"value": "4", "reason": "The broker said so"},
        )
        assert done.status_code == 200, done.text
    assert sorted(heading for _, heading in _runs(office, s, "vehicle_group", "loss")) == [
        "4 vehicles: special types (local, OR), added by hand",
        "4 vehicles: trucks, tractors and trailers (local)",
        "Claim 4471-B, added by hand",
    ]


def test_only_conflicts_are_listed_as_conflicts(office: Office) -> None:  # noqa: F811
    premiums = [
        {"line": GL, "amount": "about 40 to 50"},
        {"line": "property", "amount": "attached"},
    ]
    s = office.opens(
        office.application(insured__legal_name=ALDER, broker__office="Nowhere Office"),
        office.table("loss_run", {"claim_number": "C-1"}),
        lines=(GL, "property"), premiums=premiums,
    )  # fmt: skip
    office.adds(s, office.application(insured__legal_name="Alder Fabrication Holdings LLC"))
    shown = office.page(s)
    codes = [note["code"] for note in shown["attention"]]
    assert codes[:3] == ["premium_unclear", "premium_unclear", "office_not_matched"]
    assert "loss_run_not_by_line" in codes
    assert [note["code"] for note in shown["conflicts"]] == ["insured_name_differs"]
    assert shown["conflicts"][0] in shown["attention"]


@pytest.mark.parametrize("delivered", [False, True])
def test_confirming_every_value_does_not_make_a_record_added_by_hand(
    office: Office,  # noqa: F811
    key: str,  # noqa: F811
    delivered: bool,
) -> None:
    if delivered:
        s = _delivered(
            office,
            key,
            vehicles=[{"vehicle_type": "special", "count": 3}],
            claims=[{"claim_number": "A-12", "line": AUTO}],
        )
    else:
        s = office.opens(
            office.table("loss_run", {"claim_number": "A-12", "line": AUTO}), lines=(AUTO,)
        )
    for fact in office.page(s, "/facts")["facts"]:
        if fact["subject_type"] in ("vehicle_group", "loss"):
            response = office.client.post(
                f"/api/facts/{fact['id']}/confirm", headers=office.headers
            )
            assert response.status_code == 200, response.text
    records = [
        f
        for f in office.page(s, "/facts")["facts"]
        if f["subject_type"] in ("vehicle_group", "loss")
    ]
    assert {f["status"] for f in records} == {"confirmed"}
    expected = {"Claim A-12"}
    if delivered:
        expected.add("3 vehicles: special types")
    assert {f["subject_label"] for f in records} == expected


@pytest.mark.parametrize("same_time", [True, False])
def test_equal_groups_keep_their_numbers_after_a_correction(
    office: Office,  # noqa: F811
    key: str,  # noqa: F811
    same_time: bool,
) -> None:
    # With equal times the smaller id is written second. Otherwise the older group
    # must come first even though the database returns it second and its id is larger.
    ids = iter((2, 1) if same_time else (1, 2))

    def give_id(session: object, row: object) -> None:
        if isinstance(row, VehicleGroup):
            row.id = UUID(int=next(ids))

    event.listen(office.db, "transient_to_pending", give_id)
    group = {"vehicle_type": "trucks", "count": 3, "total_value": "27000"}
    s = _delivered(office, key, vehicles=[group | {"unit": "truck"}, group | {"unit": "tractor"}])
    if same_time:
        first, second = sorted(s.vehicle_groups, key=lambda g: g.id)
    else:
        second, first = s.vehicle_groups
        first.created_at -= timedelta(hours=1)
        office.db.flush()
        office.db.expire_all()
    expected = [
        (str(g.id), f"3 vehicles: trucks, tractors and trailers ({n} of 2)")
        for n, g in enumerate((first, second), 1)
    ]
    assert _runs(office, s, "vehicle_group") == expected
    value = next(
        f
        for f in office.page(s, "/facts")["facts"]
        if f["field"] == "total_value" and f["subject_id"] == str(first.id)
    )
    changed = office.client.post(
        f"/api/facts/{value['id']}/override",
        headers=office.headers,
        json={"value": "21000", "reason": "The broker corrected the value"},
    )
    assert changed.status_code == 200, changed.text
    office.db.expire_all()
    assert _runs(office, s, "vehicle_group") == expected
