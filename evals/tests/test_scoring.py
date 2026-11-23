"""The scorer is right about right and wrong answers, and honest about what it did not measure.

The answer-key model stands in for the language model here. It reads perfectly
by construction, so a 100% score in these tests says the scorer and the
built-in provider's plumbing work. It says nothing about extraction quality.
"""

from __future__ import annotations

import os

# A workspace .env naming a Foundry route (and its deployment) cannot reach these tests.
os.environ.update(MODEL_ROUTE="anthropic", MODEL_NAME="claude-opus-5-5", MODEL_EFFORT="high")

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from app import llm
from app.config import get_settings
from app.enums import DocumentType
from app.extraction import registry
from app.extraction.interface import ExtractedValue, ExtractionResult
from uw_evals import cli, dataset, report
from uw_evals.answer_key_model import AnswerKeyModel
from uw_evals.scoring import score_document
from uw_synth.documents import RenderedDocument, RenderedEmail

TEST_SET = dataset.build()


def _whole_email(documents: list[RenderedDocument]) -> RenderedEmail:
    return RenderedEmail(
        filename="set.eml",
        data=b"Subject: test set\n\n",
        message_id="<set>",
        expected="new_submission",
        submission_references=[],
        documents=documents,
    )


@pytest.fixture
def answer_key(monkeypatch: pytest.MonkeyPatch) -> Callable[..., AnswerKeyModel]:
    def install(tamper: Any = None) -> AnswerKeyModel:
        model = AnswerKeyModel(
            TEST_SET.dataset, [*TEST_SET.emails, _whole_email(TEST_SET.documents)], tamper
        )
        monkeypatch.setattr(llm, "get_client", lambda: model)
        return model

    return install


def _builtin(document: RenderedDocument) -> ExtractionResult:
    kind = DocumentType(document.kind)
    provider = registry.provider_named(registry.SLOT_FOR_TYPE[kind], "builtin")
    return provider(dataset.stored(document), kind)


def _one(kind: str, layout: str | None = None, claims: int = 0) -> RenderedDocument:
    return next(
        d
        for d in TEST_SET.documents
        if d.kind == kind
        and (layout is None or d.layout == layout)
        and sum(1 for x in d.labels if x.field.endswith(".claim_number")) >= claims
    )


def test_the_set_covers_every_layout_and_is_the_same_every_time() -> None:
    # An application and a loss run each, a statement of values for property, and the
    # schedules of named insureds and of vehicles where a submission has them.
    submissions = TEST_SET.dataset.submissions
    assert len(submissions) == 24
    with_property = sum(1 for s in submissions if "property" in s.lines)
    named = sum(1 for s in submissions if s.named_insured_schedule)
    vehicles = sum(1 for s in submissions if s.vehicles)
    assert named and vehicles
    assert len(TEST_SET.documents) == 2 * 24 + with_property + named + vehicles
    layouts = {(d.kind, d.layout) for d in TEST_SET.documents}
    assert len(layouts) == 2 + 3 + 4 + 2 + 2
    again = dataset.build()
    assert [d.data for d in again.documents] == [d.data for d in TEST_SET.documents]


def test_a_perfect_reading_scores_every_field_correct(
    answer_key: Callable[..., AnswerKeyModel],
) -> None:
    answer_key()
    scores = report.run_provider(TEST_SET, "builtin")
    assert all(s.measured for s in scores)
    for score in scores:
        total = score.total()
        assert total.labelled > 0
        assert (total.correct, total.wrong, total.missing, total.extra) == (
            total.labelled,
            0,
            0,
            0,
        ), (score.filename, score.mistakes[:3])
        assert score.evidence["not_found"] == 0 and score.evidence["unevidenced"] == 0
    # Every field of the schema that the documents print has been scored.
    scored = {path for s in scores for path in s.fields}
    assert {"insured.legal_name", "claims[].status", "claims[].date_reported"} <= scored
    assert {"buildings[].construction_type", "loss_run.total_incurred"} <= scored
    # Generator 0.6.0: every new group, in every document type that carries it.
    assert {
        "exposures[].line", "exposures[].measure", "exposures[].amount", "exposures[].state",
        "exposures[].unit_label", "exposure_periods[].kind", "exposure_periods[].amount",
        "underlying[].carrier", "underlying[].premium", "coverage.excess.attachment_point",
        "broker.office", "broker.retailer", "buildings[].roof_year",
        "loss_periods[].valuation_date", "named_insureds[].name", "named_insureds[].relation",
        "vehicle_list[].vin", "vehicle_list[].model_year", "vehicle_list[].vehicle_type",
    } <= scored  # fmt: skip
    kinds = {(s.kind, s.layout) for s in scores}
    for kind in ("named_insured_schedule", "vehicle_schedule"):
        assert {layout for k, layout in kinds if k == kind} == {"pdf", "xlsx"}


def test_wrong_missing_and_extra_values_are_counted(
    answer_key: Callable[..., AnswerKeyModel],
) -> None:
    answer_key()
    document = _one("loss_run", "pdf_table", claims=3)
    result = _builtin(document)
    labelled = len(document.labels)
    for value in result.values:
        if value.field == "claims[0].paid":
            value.value = "1.00"
        if value.field == "loss_run.valuation_date":
            value.value = "not a date"
    result.values = [v for v in result.values if v.field != "claims[1].status"]
    result.values.append(ExtractedValue(field="claims[98].claim_number", value="XXX-00-00000"))
    result.values.append(ExtractedValue(field="claims[98].paid", value="5"))

    score = score_document(document, result)
    assert score.fields["claims[].paid"].wrong == 1
    assert score.fields["claims[].paid"].extra == 1
    assert score.fields["claims[].status"].missing == 1
    assert score.fields["loss_run.valuation_date"].wrong == 1
    assert score.fields["claims[].claim_number"].extra == 1
    total = score.total()
    assert (total.labelled, total.correct) == (labelled, labelled - 3)
    assert total.accuracy == pytest.approx((labelled - 3) / labelled)
    assert {m.field for m in score.mistakes} >= {"claims[0].paid", "claims[1].status"}


def test_claims_in_a_different_order_are_matched_by_claim_number(
    answer_key: Callable[..., AnswerKeyModel],
) -> None:
    answer_key()
    document = _one("loss_run", claims=3)
    result = _builtin(document)
    count = sum(1 for v in result.values if v.field.endswith(".claim_number"))
    for value in result.values:
        if value.field.startswith("claims["):
            index, _, name = value.field[len("claims[") :].partition("].")
            value.field = f"claims[{count - 1 - int(index)}].{name}"
    total = score_document(document, result).total()
    assert total.correct == total.labelled and total.extra == 0


def test_formatting_differences_are_not_mistakes(
    answer_key: Callable[..., AnswerKeyModel],
) -> None:
    answer_key()
    document = _one("application")
    result = _builtin(document)
    for value in result.values:
        if value.field == "insured.annual_revenue":
            value.value = f"${float(value.value):,.2f}"
        if value.field == "submission.effective_date":
            year, month, day = value.value.split("-")
            value.value = f"{month}/{day}/{year}"
        if value.field == "insured.legal_name":
            value.value = f"  {value.value.upper()} "
    total = score_document(document, result).total()
    assert total.correct == total.labelled


def test_the_placeholder_is_measured_and_reads_nothing() -> None:
    scores = report.run_provider(TEST_SET, "in-house")
    assert all(s.measured for s in scores)
    total = report._sum(scores)
    assert total.labelled > 1500
    assert (total.correct, total.missing) == (0, total.labelled)


def test_with_no_model_and_no_recordings_nothing_is_guessed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("MODEL_MODE", "replay")
    monkeypatch.setenv("MODEL_RECORDINGS_DIR", str(tmp_path / "recordings"))
    get_settings.cache_clear()
    llm.get_client.cache_clear()
    try:
        cli_out = tmp_path / "out"
        monkeypatch.setattr("sys.argv", ["uw-eval", "--count", "3", "--out", str(cli_out)])
        cli.main()
        markdown = (cli_out / "report.md").read_text()
        assert (cli_out / "report.json").exists()
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
        llm.get_client.cache_clear()

    assert "mode `replay`" in markdown
    assert "| builtin | Loss run | 0 of 3 | | | | | | not measured | |" in markdown
    assert "No recorded response" in markdown
    assert "| in-house | Application | 3 of 3 |" in markdown and "| 0.0% |" in markdown
    assert "## Per field: in-house" in markdown and "## Per field: builtin" not in markdown
    three = dataset.build(count=3)
    assert f"Document classification | 0 of {len(three.documents)} |  | not measured" in markdown


def test_the_report_lists_accuracy_per_field_per_provider(
    answer_key: Callable[..., AnswerKeyModel],
) -> None:
    def misread(task: str, data: dict[str, Any]) -> dict[str, Any]:
        if task == "extract.loss_run":
            for value in data["values"]:
                if value["field"].endswith(".status"):
                    value["value"] = "open"
        return data

    answer_key(misread)
    result = report.build(TEST_SET, ["builtin", "in-house"])
    markdown = report.to_markdown(result)
    assert "## Per field: builtin" in markdown and "## Per field: in-house" in markdown
    assert "### Loss run (24 documents)" in markdown
    assert "### Schedule of named insureds" in markdown and "### Schedule of vehicles" in markdown
    assert "| `vehicle_list[].vin` |" in markdown and "| `exposures[].measure` |" in markdown
    status = next(line for line in markdown.splitlines() if line.startswith("| `claims[].status`"))
    cells = [c.strip() for c in status.split("|")]
    assert int(cells[3]) < int(cells[2]) and cells[7] != "100.0%"
    assert "| pdf_table |" in markdown and "| xlsx_block |" in markdown
    assert "Provider version: `1.0.0+answer-key-stand-in`" in markdown
    classification = next(s for s in result.steps if s.name == "Document classification")
    assert classification.correct == classification.total == len(TEST_SET.documents)
    assert '"claims[].status"' in report.to_json(result)


def test_a_document_type_no_slot_reads_is_not_measured(
    monkeypatch: pytest.MonkeyPatch, answer_key: Callable[..., AnswerKeyModel]
) -> None:
    answer_key()
    slots = {k: v for k, v in registry.SLOT_FOR_TYPE.items() if k != DocumentType.VEHICLE_SCHEDULE}
    monkeypatch.setattr(registry, "SLOT_FOR_TYPE", slots)
    scores = report.run_provider(TEST_SET, "builtin")
    skipped = [s for s in scores if not s.measured]
    assert skipped and all(s.kind == "vehicle_schedule" for s in skipped)
    assert all(s.reason == "No extraction slot reads a vehicle_schedule" for s in skipped)
    markdown = report.to_markdown(report.Report(meta=_meta(), providers={"builtin": scores}))
    assert f"| builtin | Schedule of vehicles | 0 of {len(skipped)} |" in markdown


def _meta() -> dict[str, Any]:
    return {
        "documents": len(TEST_SET.documents),
        "submissions": 24,
        "generator_version": "0.6.0",
        "seed": dataset.SEED,
        "as_of": dataset.AS_OF.isoformat(),
        "model": "answer-key-stand-in",
        "model_mode": "test",
        "model_status": "test",
    }
