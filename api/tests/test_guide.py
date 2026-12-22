"""The appetite guide uploaded: passages by code, rules drafted
by the answer-key stand-in and checked like loaded ones, what changed since the current
version, the walk-through, and submitting only once everything is decided."""

from __future__ import annotations

import io
import uuid
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from app import llm
from app.enums import (
    CustomFieldOrigin,
    CustomFieldStatus,
    Decision,
    PassageKind,
    RuleOrigin,
    VersionStatus,
)
from app.guide import chat, passages, upload
from app.main import app
from app.models import ConfigVersion, CustomField, GuideNote, Rule
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session
from uw_evals.drafting import DraftingAnswerKey, Tamper, expected_rules
from uw_synth.inputs import APPETITE_GUIDE, APPETITE_GUIDE_PDF
from uw_synth.inputs.derive import LINE_COLUMNS

SignIn = Callable[[str], dict[str, str]]


def path(*parts: str) -> str:
    return passages.SEPARATOR.join(parts)


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class InlineDrafting:
    """Drafts at once on the test's own session, instead of after the response."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def draft(self, version_id: uuid.UUID) -> None:
        version = self._db.get_one(ConfigVersion, version_id)
        upload.draft(self._db, version)
        self._db.flush()
        self.ask(version_id)

    def ask(self, version_id: uuid.UUID) -> None:
        version = self._db.get_one(ConfigVersion, version_id)
        if version.status == "draft" and upload.state(self._db, version).state == "drafted":
            chat.ask(self._db, version)
            self._db.flush()

    def reply(self, version_id: uuid.UUID, message_id: uuid.UUID) -> None:
        chat.reply(self._db, self._db.get_one(ConfigVersion, version_id), message_id)
        self._db.flush()


@pytest.fixture
def drafting(client: TestClient, db: Session) -> Iterator[None]:
    app.dependency_overrides[upload.get_scheduler] = lambda: InlineDrafting(db)
    yield


@pytest.fixture
def stand_in(monkeypatch: pytest.MonkeyPatch) -> Callable[..., DraftingAnswerKey]:
    def install(
        tamper: Tamper | None = None, reply_tamper: Tamper | None = None
    ) -> DraftingAnswerKey:
        model = DraftingAnswerKey(tamper, reply_tamper)
        monkeypatch.setattr(llm, "get_client", lambda: model)
        return model

    return install


def _upload(
    client: TestClient, sign_in: SignIn, name: str, data: bytes, expect: int = 201
) -> dict[str, Any]:
    kind = "application/pdf" if name.endswith(".pdf") else XLSX
    response = client.post(
        "/api/guide/upload", headers=sign_in("margarethe"), files={"file": (name, data, kind)}
    )
    assert response.status_code == expect, response.text
    return response.json()  # type: ignore[no-any-return]


def _guide(client: TestClient, sign_in: SignIn, version_id: str) -> dict[str, Any]:
    response = client.get(f"/api/guide/versions/{version_id}", headers=sign_in("margarethe"))
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def _rules(guide: dict[str, Any]) -> list[dict[str, Any]]:
    return [r for step in guide["steps"] for p in step["passages"] for r in p["rules"]] + [
        r for step in guide["steps"] for r in step["rules"]
    ]


def _changed_cell(locator: str, value: str) -> bytes:
    workbook = load_workbook(APPETITE_GUIDE)
    sheet, cell = locator.split("!")
    workbook[sheet][cell] = value
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


# -- passages -------------------------------------------------------------------------------


def _grid(split: passages.Split, kind: PassageKind) -> tuple[list[Any], list[Any]]:
    lines = {k.replace(" ", "").casefold() for k in LINE_COLUMNS}
    found = [p for p in split.passages if p.kind == kind]
    status = []
    commentary = []
    for p in found:
        heading = (
            passages.column_of(p.kind, p.context)
            if kind == PassageKind.TABLE_CELL
            else (p.text.split(": ", 1)[0])
        )
        assert heading is not None
        if heading.replace(" ", "").casefold() in lines:
            status.append(p)
        elif heading.casefold().startswith("commentary"):
            commentary.append(p)
    return status, commentary


def test_the_excel_guide_splits_into_its_cells_with_their_headings() -> None:
    split = passages.split(APPETITE_GUIDE.name, None, APPETITE_GUIDE.read_bytes())
    status, commentary = _grid(split, PassageKind.TABLE_CELL)
    assert (len(status), len(commentary)) == (75, 15)
    hvac = next(p for p in status if p.locator == "Synthetic Appetite!E8")
    assert hvac.text == "Undesirable"
    assert hvac.context == path("Construction", "HVAC", "General Liability")
    assert passages.group_of(hvac.kind, hvac.context) == path("Construction", "HVAC")
    note = next(p for p in commentary if p.locator == "Synthetic Appetite!K8")
    assert note.text == "Synthetic example: refer for assessment."
    # The SIC mapping is a reference table: shown to the model, not walked through.
    assert any("Submission SIC: 5715" in r and "HVAC" in r for r in split.references)
    assert split.pages == 3


def test_the_pdf_guide_splits_into_its_list_items_under_their_headings() -> None:
    split = passages.split(APPETITE_GUIDE_PDF.name, None, APPETITE_GUIDE_PDF.read_bytes())
    status, commentary = _grid(split, PassageKind.LIST_ITEM)
    assert (len(status), len(commentary)) == (75, 15)
    hvac = next(p for p in status if p.context and "HVAC" in p.context)
    assert hvac.context == path("Construction", "HVAC (SIC 5715, 4767, 7834)")
    assert hvac.text == "General Liability: Undesirable"
    assert hvac.page == 1
    sentences = [p.text for p in split.passages if p.kind == PassageKind.SENTENCE]
    assert sentences[-1].startswith("For each class")


def test_a_file_that_is_neither_pdf_nor_excel_is_refused(
    client: TestClient, sign_in: SignIn
) -> None:
    detail = _upload(client, sign_in, "guide.txt", b"just words", expect=422)["detail"]
    assert "PDF or an Excel workbook" in detail


# -- drafting -------------------------------------------------------------------------------


def test_a_full_draft_from_excel_equals_the_expected_rules(
    client: TestClient, sign_in: SignIn, db: Session, drafting: None, stand_in: Callable[..., Any]
) -> None:
    stand_in()
    uploaded = _upload(client, sign_in, "appetite-guide.xlsx", APPETITE_GUIDE.read_bytes())
    guide = _guide(client, sign_in, uploaded["version_id"])
    assert guide["drafting"]["state"] == "drafted", guide["drafting"]
    assert guide["document"]["filename"] == "appetite-guide.xlsx"
    assert guide["sic_codes"] == 40 and guide["mapping_changes"] == []

    expected = expected_rules()
    locators = {p["id"]: p["locator"] for step in guide["steps"] for p in step["passages"]}
    drafted = {
        (
            r["applies_to"],
            r["line"] or "",
            "; ".join(f"{c['field']} {c['is']} {c['value']}" for c in r["conditions"]),
        ): (r["outcome"], r["message"], locators[r["passage_id"]])
        for r in _rules(guide)
    }
    assert len(drafted) == 90
    assert drafted == {k: (e.outcome, e.message, e.passage) for k, e in expected.items()}
    # The seeded current version is the expected file, so every rule is carried, confirmed.
    assert guide["counts"]["carried"] == 90
    assert guide["counts"]["undecided"] == 0
    hvac = next(r for r in _rules(guide) if r["name"] == "HVAC: general liability")
    assert hvac["wording"] == (
        "On general liability, when the industry type is HVAC: "
        "Undesirable (suggest declining this line)."
    )


def test_the_pdf_drafts_the_same_rules(
    client: TestClient, sign_in: SignIn, drafting: None, stand_in: Callable[..., Any]
) -> None:
    stand_in()
    uploaded = _upload(client, sign_in, "appetite-guide.pdf", APPETITE_GUIDE_PDF.read_bytes())
    guide = _guide(client, sign_in, uploaded["version_id"])
    assert guide["counts"]["rules"] == 90 and guide["counts"]["carried"] == 90
    # The three sentences before the first class are neither covered nor marked yet.
    assert guide["counts"]["uncovered"] == 3
    step = next(s for s in guide["steps"] if s["title"].startswith(path("Construction", "HVAC")))
    assert next(p["text"] for p in step["passages"]) == "General Liability: Undesirable"


def test_an_unknown_field_becomes_a_note_saying_why(
    client: TestClient, sign_in: SignIn, db: Session, drafting: None, stand_in: Callable[..., Any]
) -> None:
    def unknown(task: str, data: dict[str, Any]) -> dict[str, Any]:
        rule = next(r for r in data["rules"] if r["name"] == "HVAC: general liability")
        rule["conditions"].append(
            {"field": "liquor_share", "is": "greater_than", "value": "50", "values": []}
        )
        return data

    stand_in(unknown)
    uploaded = _upload(client, sign_in, "appetite-guide.xlsx", APPETITE_GUIDE.read_bytes())
    version_id = uuid.UUID(uploaded["version_id"])
    rules = db.scalars(select(Rule).where(Rule.version_id == version_id)).all()
    assert len(rules) == 89
    assert not any(r.name == "HVAC: general liability" for r in rules)
    note = db.scalars(select(GuideNote).where(GuideNote.version_id == version_id)).one()
    assert "no field called 'liquor_share'" in note.text
    assert note.decision == Decision.UNDECIDED and note.passage_id is not None
    guide = _guide(client, sign_in, uploaded["version_id"])
    step = next(s for s in guide["steps"] if s["title"] == path("Construction", "HVAC"))
    cell = next(p for p in step["passages"] if p["column"] == "General Liability")
    assert cell["covered_by"] == "note" and cell["notes"][0]["by_model"] is True


def test_a_malformed_rule_is_not_stored_as_a_rule(
    client: TestClient, sign_in: SignIn, db: Session, drafting: None, stand_in: Callable[..., Any]
) -> None:
    def malformed(task: str, data: dict[str, Any]) -> dict[str, Any]:
        rules = data["rules"]
        rules[0]["conditions"] = []  # no condition
        rules[1]["conditions"][0]["is"] = "greater_than"  # a choice field is not a number
        rules[2]["passage"] = "P999"  # not a passage of the guide
        rules[3]["line"] = "general_liability"  # a rule on the submission names no line
        rules[3]["applies_to"] = "submission"
        return data

    stand_in(malformed)
    uploaded = _upload(client, sign_in, "appetite-guide.xlsx", APPETITE_GUIDE.read_bytes())
    version_id = uuid.UUID(uploaded["version_id"])
    assert len(db.scalars(select(Rule).where(Rule.version_id == version_id)).all()) == 86
    notes = db.scalars(select(GuideNote).where(GuideNote.version_id == version_id)).all()
    reasons = [n.text for n in notes]
    assert len(notes) == 4
    assert any("it has no condition" in r for r in reasons)
    assert any("cannot be compared with greater than" in r for r in reasons)
    assert any("P999" in r for r in reasons)
    assert any("not about one line" in r for r in reasons)
    assert next(n for n in notes if "P999" in n.text).passage_id is None


def test_without_a_model_drafting_fails_and_can_be_tried_again(
    client: TestClient, sign_in: SignIn, drafting: None, stand_in: Callable[..., Any]
) -> None:
    uploaded = _upload(client, sign_in, "appetite-guide.xlsx", APPETITE_GUIDE.read_bytes())
    guide = _guide(client, sign_in, uploaded["version_id"])
    assert guide["drafting"]["state"] == "failed"
    assert "No language model is configured" in guide["drafting"]["message"]
    # The passages are there to walk through even so.
    assert guide["counts"]["passages"] == 94 and guide["counts"]["uncovered"] == 94
    # Nothing is listed as dropped from the current version before anything is drafted.
    assert guide["counts"]["removed"] == 0

    stand_in()
    again = client.post(
        f"/api/guide/versions/{uploaded['version_id']}/draft", headers=sign_in("margarethe")
    )
    assert again.status_code == 200, again.text
    guide = _guide(client, sign_in, uploaded["version_id"])
    assert guide["drafting"]["state"] == "drafted" and guide["counts"]["rules"] == 90
    refused = client.post(
        f"/api/guide/versions/{uploaded['version_id']}/draft", headers=sign_in("margarethe")
    )
    assert refused.status_code == 409


# -- what changed, the walk-through, submitting --------------------------------------------


def test_one_changed_cell_carries_89_rules_and_offers_one_change_then_submits(
    client: TestClient, sign_in: SignIn, db: Session, drafting: None, stand_in: Callable[..., Any]
) -> None:
    stand_in()
    data = _changed_cell("Synthetic Appetite!E8", "Preferred")
    uploaded = _upload(client, sign_in, "appetite-guide.xlsx", data)
    version_id = uploaded["version_id"]
    guide = _guide(client, sign_in, version_id)
    counts = guide["counts"]
    assert (counts["carried"], counts["changed"], counts["new"], counts["removed"]) == (
        89,
        1,
        0,
        0,
    )
    changed = [r for r in _rules(guide) if r["change"] != "carried"]
    assert len(changed) == 1
    rule = changed[0]
    assert rule["decision"] == "undecided" and rule["outcome"] == "prefer"
    assert rule["wording"] == "On general liability, when the industry type is HVAC: Preferred."
    assert rule["was"] == (
        "On general liability, when the industry type is HVAC: "
        "Undesirable (suggest declining this line)."
    )
    # Only the HVAC row and the sentences before the grid wait on the CUO.
    waiting = [s["title"] for s in guide["steps"] if s["changed"]]
    assert path("Construction", "HVAC") in waiting
    assert not any(t.startswith(path("Construction", "Alarm")) for t in waiting)

    owner = sign_in("margarethe")
    refused = client.post(f"/api/config/versions/{version_id}/submit", headers=owner, json={})
    assert refused.status_code == 409
    assert "1 rules are undecided" in refused.json()["detail"]
    assert "4 passages are not covered" in refused.json()["detail"]

    confirmed = client.post(
        f"/api/config/rules/{rule['id']}/decision", headers=owner, json={"decision": "confirmed"}
    )
    assert confirmed.status_code == 200
    for step in guide["steps"]:
        for passage in step["passages"]:
            if passage["covered_by"] == "none":
                marked = client.post(
                    f"/api/guide/passages/{passage['id']}/disposition",
                    headers=owner,
                    json={"disposition": "no_rule_needed"},
                )
                assert marked.status_code == 200, marked.text
    submitted = client.post(f"/api/config/versions/{version_id}/submit", headers=owner, json={})
    assert submitted.status_code == 200, submitted.text
    approved = client.post(
        f"/api/config/versions/{version_id}/approve",
        headers=sign_in("silas"),
        json={"round": submitted.json()["approvals"][-1]["round"]},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"


def test_a_rule_the_new_guide_drops_is_listed_and_can_be_kept(
    client: TestClient, sign_in: SignIn, db: Session, drafting: None, stand_in: Callable[..., Any]
) -> None:
    def drop(task: str, data: dict[str, Any]) -> dict[str, Any]:
        data["rules"] = [r for r in data["rules"] if r["name"] != "HVAC: general liability"]
        return data

    stand_in(drop)
    uploaded = _upload(client, sign_in, "appetite-guide.xlsx", APPETITE_GUIDE.read_bytes())
    guide = _guide(client, sign_in, uploaded["version_id"])
    assert guide["counts"]["removed"] == 1
    step = next(s for s in guide["steps"] if s["title"] == path("Construction", "HVAC"))
    [gone] = step["removed"]
    assert gone["name"] == "HVAC: general liability"
    kept = client.post(
        f"/api/guide/versions/{uploaded['version_id']}/keep",
        headers=sign_in("margarethe"),
        json={"rule_id": gone["rule_id"]},
    )
    assert kept.status_code == 201, kept.text
    assert kept.json()["origin"] == RuleOrigin.CARRIED and kept.json()["decision"] == "confirmed"
    guide = _guide(client, sign_in, uploaded["version_id"])
    assert guide["counts"]["removed"] == 0 and guide["counts"]["carried"] == 90
    cell = next(
        p
        for s in guide["steps"]
        if s["title"] == path("Construction", "HVAC")
        for p in s["passages"]
        if p["column"] == "General Liability"
    )
    assert cell["covered_by"] == "rule"


def test_the_file_comes_back_as_uploaded_and_other_versions_are_not_found(
    client: TestClient, sign_in: SignIn, drafting: None, stand_in: Callable[..., Any]
) -> None:
    stand_in()
    data = APPETITE_GUIDE_PDF.read_bytes()
    uploaded = _upload(client, sign_in, "appetite-guide.pdf", data)
    listed = client.get("/api/guide", headers=sign_in("margarethe")).json()
    assert listed[0]["version_id"] == uploaded["version_id"]
    file = client.get(
        f"/api/guide/documents/{uploaded['document_id']}/file", headers=sign_in("constance")
    )
    assert file.status_code == 200 and file.content == data
    missing = client.get(f"/api/guide/versions/{uuid.uuid4()}", headers=sign_in("margarethe"))
    assert missing.status_code == 404


def test_a_passage_cannot_be_marked_once_the_version_is_not_a_draft(
    client: TestClient, sign_in: SignIn, db: Session, drafting: None, stand_in: Callable[..., Any]
) -> None:
    stand_in()
    uploaded = _upload(client, sign_in, "appetite-guide.pdf", APPETITE_GUIDE_PDF.read_bytes())
    version = db.get_one(ConfigVersion, uuid.UUID(uploaded["version_id"]))
    discarded = client.post(
        f"/api/config/versions/{version.id}/discard", headers=sign_in("margarethe")
    )
    assert discarded.status_code == 200
    guide = _guide(client, sign_in, uploaded["version_id"])
    passage = guide["steps"][0]["passages"][0]
    refused = client.post(
        f"/api/guide/passages/{passage['id']}/disposition",
        headers=sign_in("margarethe"),
        json={"disposition": "no_rule_needed"},
    )
    assert refused.status_code == 409


# -- found in review ------------------------------------------------------------------------


def test_a_version_discarded_while_the_model_drafts_gets_nothing_stored(
    client: TestClient, sign_in: SignIn, db: Session, drafting: None, stand_in: Callable[..., Any]
) -> None:
    def discard_meanwhile(task: str, data: dict[str, Any]) -> dict[str, Any]:
        version = db.scalars(
            select(ConfigVersion).order_by(ConfigVersion.number.desc()).limit(1)
        ).one()
        version.status = VersionStatus.DISCARDED
        db.flush()
        return data

    stand_in(discard_meanwhile)
    uploaded = _upload(client, sign_in, "appetite-guide.xlsx", APPETITE_GUIDE.read_bytes())
    version_id = uuid.UUID(uploaded["version_id"])
    assert db.scalars(select(Rule).where(Rule.version_id == version_id)).all() == []
    guide = _guide(client, sign_in, uploaded["version_id"])
    assert guide["drafting"]["state"] == "failed"
    assert "stopped being a draft" in guide["drafting"]["message"]


def test_a_rule_cannot_be_kept_before_the_rules_are_drafted(
    client: TestClient, sign_in: SignIn, db: Session, drafting: None
) -> None:
    uploaded = _upload(client, sign_in, "appetite-guide.xlsx", APPETITE_GUIDE.read_bytes())
    base = db.get_one(ConfigVersion, uuid.UUID(uploaded["version_id"])).based_on_version_id
    rule = db.scalars(select(Rule).where(Rule.version_id == base).limit(1)).one()
    refused = client.post(
        f"/api/guide/versions/{uploaded['version_id']}/keep",
        headers=sign_in("margarethe"),
        json={"rule_id": str(rule.id)},
    )
    assert refused.status_code == 409


def test_a_note_citing_no_passage_says_so_and_a_changed_description_is_a_change(
    client: TestClient, sign_in: SignIn, db: Session, drafting: None, stand_in: Callable[..., Any]
) -> None:
    def tamper(task: str, data: dict[str, Any]) -> dict[str, Any]:
        data["notes"].append({"passage": "P999", "text": "Ask about liquor sales."})
        data["sic_codes"][0]["description"] = "Something else"
        return data

    stand_in(tamper)
    uploaded = _upload(client, sign_in, "appetite-guide.xlsx", APPETITE_GUIDE.read_bytes())
    note = db.scalars(
        select(GuideNote).where(GuideNote.version_id == uuid.UUID(uploaded["version_id"]))
    ).one()
    assert note.passage_id is None and "P999, which is not a passage" in note.text
    guide = _guide(client, sign_in, uploaded["version_id"])
    [change] = guide["mapping_changes"]
    assert change["change"] == "changed" and change["description"].endswith("→ Something else")


# -- the clarification chat ---------------------------------------------------


def _thread(client: TestClient, sign_in: SignIn, version_id: str) -> dict[str, Any]:
    response = client.get(f"/api/guide/versions/{version_id}/thread", headers=sign_in("margarethe"))
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def _say(
    client: TestClient,
    sign_in: SignIn,
    version_id: str,
    body: str,
    passage_ids: list[str] | None = None,
    expect: int = 202,
) -> dict[str, Any]:
    response = client.post(
        f"/api/guide/versions/{version_id}/messages",
        headers=sign_in("margarethe"),
        json={"body": body, "passage_ids": passage_ids or []},
    )
    assert response.status_code == expect, response.text
    if expect != 202:
        return response.json()  # type: ignore[no-any-return]
    # The reply comes after the answer (at once here): read the conversation again.
    return _thread(client, sign_in, version_id)


@pytest.fixture
def pdf_draft(
    client: TestClient, sign_in: SignIn, drafting: None, stand_in: Callable[..., Any]
) -> Callable[..., str]:
    def make(reply_tamper: Tamper | None = None) -> str:
        stand_in(None, reply_tamper)
        data = APPETITE_GUIDE_PDF.read_bytes()
        return str(_upload(client, sign_in, "appetite-guide.pdf", data)["version_id"])

    return make


def test_after_drafting_the_assistant_asks_about_what_it_could_not_draft(
    client: TestClient, sign_in: SignIn, pdf_draft: Callable[..., str]
) -> None:
    version_id = pdf_draft()
    thread = _thread(client, sign_in, version_id)
    assert thread["state"] == "idle"
    questions = thread["messages"]
    # The two sentences before the grid; the disclaimer is not asked about.
    assert [m["author"] for m in questions] == ["model", "model"]
    assert questions[0]["body"].startswith("Should “Invented for testing")
    guide = _guide(client, sign_in, version_id)
    asked = [p for s in guide["steps"] for p in s["passages"] if p["asked"]]
    assert [p["id"] for p in asked] == [q["passage_ids"][0] for q in questions]


def test_an_answer_proposes_a_note_citing_the_passage_and_the_message(
    client: TestClient, sign_in: SignIn, db: Session, pdf_draft: Callable[..., str]
) -> None:
    version_id = pdf_draft()
    question = _thread(client, sign_in, version_id)["messages"][1]
    passage_id = question["passage_ids"][0]
    thread = _say(client, sign_in, version_id, "Every class is read this way.", [passage_id])
    assert thread["state"] == "idle"
    reply = thread["messages"][-1]
    assert reply["author"] == "model" and reply["passage_ids"] == [passage_id]
    [note_id] = reply["proposed"]["notes"]
    note = db.get_one(GuideNote, uuid.UUID(note_id))
    assert str(note.passage_id) == passage_id
    assert str(note.source_message_id) == reply["id"]
    assert note.origin == RuleOrigin.CLARIFIED and note.decision == Decision.UNDECIDED


def test_a_rule_from_a_plain_instruction_proposes_a_field_and_confirming_confirms_both(
    client: TestClient, sign_in: SignIn, db: Session, pdf_draft: Callable[..., str]
) -> None:
    version_id = pdf_draft()
    thread = _say(
        client, sign_in, version_id, "Flag restaurants where liquor is more than half of sales"
    )
    reply = thread["messages"][-1]
    [rule_id] = reply["proposed"]["rules"]
    [field_id] = reply["proposed"]["fields"]
    rule = db.get_one(Rule, uuid.UUID(rule_id))
    assert rule.origin == RuleOrigin.CLARIFIED and rule.decision == Decision.UNDECIDED
    assert rule.passage_id is None and str(rule.source_message_id) == reply["id"]
    field = db.get_one(CustomField, uuid.UUID(field_id))
    assert (field.status, field.origin) == (CustomFieldStatus.PROPOSED, CustomFieldOrigin.MODEL)

    guide = _guide(client, sign_in, version_id)
    step = next(s for s in guide["steps"] if s["title"] == "Not tied to a passage")
    [proposed] = step["rules"]
    assert proposed["proposes"] == ["Share of sales from liquor"]
    assert proposed["wording"] == (
        "When the industry type is Restaurants and the share of sales from liquor is more "
        "than 50: Considered."
    )
    assert guide["proposed_fields"][0]["rules"] == 1

    owner = sign_in("margarethe")
    confirmed = client.post(f"/api/guide/rules/{rule_id}/confirm", headers=owner)
    assert confirmed.status_code == 200, confirmed.text
    db.refresh(field)
    assert field.status == CustomFieldStatus.ACTIVE
    assert db.get_one(Rule, uuid.UUID(rule_id)).decision == Decision.CONFIRMED


def test_rejecting_a_proposed_field_rejects_its_rules(
    client: TestClient, sign_in: SignIn, db: Session, pdf_draft: Callable[..., str]
) -> None:
    version_id = pdf_draft()
    reply = _say(client, sign_in, version_id, "Flag restaurants with liquor over half")["messages"][
        -1
    ]
    [field_id] = reply["proposed"]["fields"]
    rejected = client.post(f"/api/guide/fields/{field_id}/reject", headers=sign_in("margarethe"))
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "retired"
    [rule_id] = reply["proposed"]["rules"]
    assert db.get_one(Rule, uuid.UUID(rule_id)).decision == Decision.REJECTED


def test_what_cannot_be_expressed_becomes_a_note_citing_the_message(
    client: TestClient, sign_in: SignIn, db: Session, pdf_draft: Callable[..., str]
) -> None:
    def impossible(task: str, data: dict[str, Any]) -> dict[str, Any]:
        rule = data["rules"][0]
        data["fields"] = []  # it tests a field it does not propose
        rule["conditions"][1]["field"] = "custom.weather_risk"
        return data

    version_id = pdf_draft(impossible)
    reply = _say(client, sign_in, version_id, "Flag restaurants by liquor and weather")["messages"][
        -1
    ]
    assert reply["proposed"]["rules"] == []
    [note_id] = reply["proposed"]["notes"]
    note = db.get_one(GuideNote, uuid.UUID(note_id))
    assert "no field called 'custom.weather_risk'" in note.text
    assert str(note.source_message_id) == reply["id"]


def test_the_models_output_never_changes_a_decided_rule(
    client: TestClient, sign_in: SignIn, db: Session, pdf_draft: Callable[..., str]
) -> None:
    version_id = pdf_draft()
    decided = db.scalars(
        select(Rule).where(
            Rule.version_id == uuid.UUID(version_id), Rule.name == "HVAC: general liability"
        )
    ).one()
    before = (decided.decision, decided.outcome, decided.conditions, decided.message)

    def replace(task: str, data: dict[str, Any]) -> dict[str, Any]:
        rule = data["rules"][0]
        rule["replaces"] = f"R{decided.ordinal}"
        rule["conditions"] = [
            {"field": "industry_type", "is": "equals", "value": "HVAC", "values": []}
        ]
        rule["applies_to"], rule["line"] = "line", "general_liability"
        return data

    stand_in_reply = _say(client, sign_in, version_id, "Liquor: HVAC general liability", [])
    assert stand_in_reply["state"] == "idle"
    db.refresh(decided)
    assert (decided.decision, decided.outcome, decided.conditions, decided.message) == before
    # With a replacement proposed, the old rule stays as decided and the new one waits.
    version_id = pdf_draft(replace)
    decided = db.scalars(
        select(Rule).where(
            Rule.version_id == uuid.UUID(version_id), Rule.name == "HVAC: general liability"
        )
    ).one()
    reply = _say(client, sign_in, version_id, "Liquor matters for HVAC too")["messages"][-1]
    [rule_id] = reply["proposed"]["rules"]
    proposed = db.get_one(Rule, uuid.UUID(rule_id))
    assert proposed.decision == Decision.UNDECIDED
    db.refresh(decided)
    assert decided.decision == Decision.CONFIRMED and decided.outcome == before[1]
    guide = _guide(client, sign_in, version_id)
    step = next(s for s in guide["steps"] if s["title"] == "Not tied to a passage")
    assert step["rules"][0]["was"].startswith("On general liability, when the industry type")


def test_without_a_model_the_reply_fails_and_the_draft_is_untouched(
    client: TestClient, sign_in: SignIn, db: Session, pdf_draft: Callable[..., str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    version_id = pdf_draft()
    monkeypatch.setattr(llm, "get_client", lambda: llm.NoModelClient("none"))
    thread = _say(client, sign_in, version_id, "Flag restaurants with liquor")
    assert thread["state"] == "failed" and thread["failed"] == "reply"
    assert "No language model" in thread["failure"]
    rules = db.scalars(
        select(Rule).where(
            Rule.version_id == uuid.UUID(version_id), Rule.origin == RuleOrigin.CLARIFIED
        )
    ).all()
    assert rules == []


def test_a_guide_that_gives_no_sic_descriptions_changes_no_code(
    client: TestClient, sign_in: SignIn, drafting: None, stand_in: Callable[..., Any]
) -> None:
    def undescribed(task: str, data: dict[str, Any]) -> dict[str, Any]:
        for code in data["sic_codes"]:
            code["description"] = ""
        return data

    stand_in(undescribed)
    uploaded = _upload(client, sign_in, "appetite-guide.pdf", APPETITE_GUIDE_PDF.read_bytes())
    assert _guide(client, sign_in, uploaded["version_id"])["mapping_changes"] == []


class _Deferred(InlineDrafting):
    """Leaves replies and asking again for later, as the product's scheduler does."""

    def reply(self, version_id: uuid.UUID, message_id: uuid.UUID) -> None:
        pass

    def ask(self, version_id: uuid.UUID) -> None:
        pass


def test_submitting_waits_while_the_assistant_is_replying(
    client: TestClient, sign_in: SignIn, db: Session, pdf_draft: Callable[..., str]
) -> None:
    version_id = pdf_draft()
    app.dependency_overrides[upload.get_scheduler] = lambda: _Deferred(db)
    thread = _say(client, sign_in, version_id, "Flag restaurants with liquor", expect=202)
    assert thread["state"] == "replying"
    refused = client.post(
        f"/api/config/versions/{version_id}/submit", headers=sign_in("margarethe"), json={}
    )
    assert refused.status_code == 409
    assert "still replying" in refused.json()["detail"]
    again = _say(client, sign_in, version_id, "And another", expect=409)
    assert "still replying" in again["detail"]


def test_questions_are_not_kept_when_the_version_is_discarded_meanwhile(
    client: TestClient,
    sign_in: SignIn,
    db: Session,
    drafting: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = DraftingAnswerKey()

    class DiscardWhileAsking:
        model = "answer-key-stand-in"

        def structured(self, **kwargs: Any) -> llm.Reply:
            reply = model.structured(**kwargs)
            if kwargs["task"] == "guide.ask":
                version = db.scalars(
                    select(ConfigVersion).order_by(ConfigVersion.number.desc()).limit(1)
                ).one()
                version.status = VersionStatus.DISCARDED
                db.flush()
            return reply

    monkeypatch.setattr(llm, "get_client", lambda: DiscardWhileAsking())
    uploaded = _upload(client, sign_in, "appetite-guide.pdf", APPETITE_GUIDE_PDF.read_bytes())
    thread = _thread(client, sign_in, uploaded["version_id"])
    assert thread["messages"] == []
    assert thread["state"] == "failed" and thread["failed"] == "ask"


def test_asking_again_after_a_failure_shows_the_assistant_at_work(
    client: TestClient,
    sign_in: SignIn,
    db: Session,
    drafting: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = DraftingAnswerKey()

    class FailsToAsk:
        model = "answer-key-stand-in"

        def structured(self, **kwargs: Any) -> llm.Reply:
            if kwargs["task"] == "guide.ask":
                raise llm.ModelUnavailable("No language model is configured")
            return model.structured(**kwargs)

    monkeypatch.setattr(llm, "get_client", lambda: FailsToAsk())
    uploaded = _upload(client, sign_in, "appetite-guide.pdf", APPETITE_GUIDE_PDF.read_bytes())
    version_id = uploaded["version_id"]
    assert _thread(client, sign_in, version_id)["failed"] == "ask"
    app.dependency_overrides[upload.get_scheduler] = lambda: _Deferred(db)
    again = client.post(f"/api/guide/versions/{version_id}/ask", headers=sign_in("margarethe"))
    assert again.status_code == 200, again.text
    assert again.json()["state"] == "asking"
