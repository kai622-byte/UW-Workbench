"""The demonstration cases that name real businesses: they load, keep the standing rules
for everything invented, stay out of the generated book, and render marked simulated."""

from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any

import pytest
from pypdf import PdfReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from uw_synth import generate, vocab
from uw_synth.cases import (
    CASE_VARIANTS,
    CASES_FILE,
    NOTICE,
    answer_key,
    load_cases,
    main,
    render_cases,
)
from uw_synth.depth import vin_is_valid, year_code
from uw_synth.documents import RenderedDocument, RenderedEmail, Variant, render_documents
from uw_synth.documents import formats as f

CASES = load_cases()
DATASET = CASES.dataset()
REFERENCES = {s.reference for s in CASES.submissions}
FIVE_LINES = {"general_liability", "commercial_auto", "workers_compensation", "excess", "property"}


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _pages(document: RenderedDocument) -> list[str]:
    return [_squash(p.extract_text()) for p in PdfReader(io.BytesIO(document.data)).pages]


# -- the file ------------------------------------------------------------------------------


def test_the_cases_load_and_every_id_resolves() -> None:
    assert len(REFERENCES) == len(CASES.submissions) >= 2
    brokers = {b.id: b for b in CASES.brokers}
    insureds = {i.id for i in CASES.insureds}
    for s in CASES.submissions:
        assert s.insured_id in insureds
        assert s.broker_id in brokers
        broker = brokers[s.broker_id]
        assert s.producer_id in {p.id for p in broker.producers}
        if s.office_id is not None:
            assert s.office_id in {o.id for o in broker.offices}
        if s.retail_broker_id is not None:
            assert s.retail_broker_id in brokers
        assert set(s.lines) == FIVE_LINES


def test_sources_invented_and_planted_belong_to_the_cases() -> None:
    for entries in (CASES.sources, CASES.invented, CASES.planted):
        assert {e.case for e in entries} == REFERENCES  # each refers to a case; each case has one
    for url in [*(s.url for s in CASES.sources), *(p.url for p in CASES.planted)]:
        assert url.startswith("https://")


# -- the standing rules, for everything invented ------------------------------------------


def _people_and_parties_text() -> str:
    """The parts of the file that are the simulated submission, not its sources."""
    return json.dumps(
        [
            [b.model_dump(mode="json") for b in CASES.brokers],
            [i.model_dump(mode="json") for i in CASES.insureds],
            [s.model_dump(mode="json") for s in CASES.submissions],
        ]
    )


def test_tax_ids_phones_and_email_addresses_are_invented() -> None:
    for insured in CASES.insureds:
        assert insured.tax_id.startswith("00-")
    for s in CASES.submissions:
        for named in s.named_insureds:
            assert named.tax_id is None or named.tax_id.startswith("00-")
    text = _people_and_parties_text()
    phones = re.findall(r"\(?\b\d{3}\)?[ .-]\d{3}-\d{4}\b", text)
    assert phones
    for phone in phones:
        assert re.search(r"555-01\d\d$", phone), phone
    addresses = re.findall(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)", text)
    assert addresses
    for domain in addresses:
        assert domain.endswith(".example"), domain


def test_carriers_class_codes_and_sic_codes_are_our_own() -> None:
    carriers = set(vocab.PRIOR_CARRIERS)
    gl = {
        c.code: c.description
        for profile in [*vocab.PROFILES, *(s.profile for s in vocab.SUB_INDUSTRIES)]
        for c in profile.gl_classes
    }
    wc = {c.code: c.description for c in vocab.WC_CLASSES}
    sic = {code for s in vocab.SUB_INDUSTRIES for code in s.sic_codes}
    for insured in CASES.insureds:
        assert insured.sic_code in sic
    for s in CASES.submissions:
        assert s.prior_carrier in carriers
        assert {u.carrier for u in s.underlying} <= carriers
        assert {loss.carrier for loss in s.losses} <= carriers
        assert {p.carrier for p in s.loss_periods} <= carriers
        for e in s.exposures:
            if e.class_code is None:
                continue
            table = gl if e.line == "general_liability" else wc
            assert e.line in {"general_liability", "workers_compensation"}, e
            assert table.get(e.class_code) == e.class_description, e


def test_every_vin_has_a_valid_check_digit_and_year() -> None:
    vehicles = [v for s in CASES.submissions for v in s.vehicles]
    assert vehicles
    for vehicle in vehicles:
        assert vin_is_valid(vehicle.vin), vehicle.vin
        assert vehicle.model_year is not None
        assert vehicle.vin[9] == year_code(vehicle.model_year), vehicle.vin


def test_no_person_in_the_cases_appears_in_their_sources() -> None:
    people = [p.name for b in CASES.brokers for p in b.producers]
    assert people
    public = " ".join(
        [*(f"{s.fact} {s.url}" for s in CASES.sources),
         *(f"{p.public_source_says} {p.url}" for p in CASES.planted)]
    ).lower()  # fmt: skip
    for name in people:
        for part in name.lower().split():
            assert part not in public, name


def test_the_cases_are_not_in_the_generated_book() -> None:
    names = {i.legal_name for i in CASES.insureds}
    book = generate(count=50)
    assert not names & {i.legal_name for i in book.insureds}
    assert not REFERENCES & {s.reference for s in book.submissions}
    # The file itself is only ever read by uw_synth.cases.
    assert CASES_FILE.name == "real-business-cases.json"


# -- the sender is a broker contact the seed knows ----------------------------------------
# Intake stops an uploaded email at "unknown sender" unless `_match_sender`
# (api/app/intake/pipeline.py) finds a producer whose email equals the sender, lowercased, or
# else a broker whose email_domain is the sender's domain. The seed's brokers and producers are
# those of `generate(seed=..., as_of=..., count=...)` with the defaults of `python -m app.seed`
# (api/app/seed/__main__.py: --seed 20261114, --count 50, --as-of today); synth tests do not
# import the api, so they are repeated here. The brokers are drawn first, before as_of is read.
SEED_SEED = 20261114
SEED_COUNT = 50


def test_every_case_is_sent_by_a_producer_the_seed_knows() -> None:
    seeded = generate(seed=SEED_SEED, count=SEED_COUNT).brokers
    producers = {p.email.lower(): (b, p) for b in seeded for p in b.producers}
    brokers = {b.id: b for b in CASES.brokers}
    for s in CASES.submissions:
        sender = s.email.sender.lower()
        assert sender in producers, f"{s.reference}: {sender} is not a seeded producer"
        seeded_broker, seeded_producer = producers[sender]
        broker = brokers[s.broker_id]
        producer = next(p for p in broker.producers if p.id == s.producer_id)
        # The submission names the broker and producer intake will match the sender to.
        assert (broker.name, broker.email_domain) == (
            seeded_broker.name,
            seeded_broker.email_domain,
        ), s.reference
        assert (producer.name, producer.email.lower()) == (
            seeded_producer.name,
            sender,
        ), s.reference
        assert sender.rpartition("@")[2] == seeded_broker.email_domain.lower()


# -- rendered ---------------------------------------------------------------------------------

EMAILS = render_cases()


def _runs(document: RenderedDocument) -> list[list[tuple[float, float, float, str]]]:
    """Per page, each piece of text drawn: its left and right edge, its baseline, the text."""
    pages = []
    for page in PdfReader(io.BytesIO(document.data)).pages:
        runs: list[tuple[float, float, float, str]] = []

        def visit(text: str, cm: object, tm: list[float], font: object, size: float) -> None:
            text = text.strip()
            if not text or not isinstance(font, dict):
                return
            left = tm[4]
            width = stringWidth(text, str(font.get("/BaseFont", "/Helvetica"))[1:], size)
            runs.append((left, left + width, tm[5], text))  # noqa: B023

        page.extract_text(visitor_text=visit)
        pages.append(runs)
    return pages


def _overprinted(document: RenderedDocument, right: float) -> list[tuple[str, str]]:
    """Pairs of text on one baseline that run into each other, and text past the margin."""
    found = []
    for runs in _runs(document):
        for i, (left, end, y, text) in enumerate(runs):
            if end > right + 0.5:
                found.append((text, "the right margin"))
            for left2, end2, y2, text2 in runs[i + 1 :]:
                if abs(y - y2) < 1 and left < end2 - 0.5 and left2 < end - 0.5:
                    found.append((text, text2))
    return found


def test_every_case_renders_as_an_email_of_pdfs() -> None:
    assert [e.submission_references for e in EMAILS] == [[s.reference] for s in CASES.submissions]
    for email in EMAILS:
        assert b"(simulated)" in email.data
        assert email.documents
        assert all(d.content_type == "application/pdf" for d in email.documents)


@pytest.mark.parametrize("variant", CASE_VARIANTS)
@pytest.mark.parametrize("index", range(len(CASES.submissions)))
def test_every_page_says_it_is_simulated(index: int, variant: Variant) -> None:
    for document in render_documents(DATASET, CASES.submissions[index], variant, notice=NOTICE):
        for page in _pages(document):
            assert _squash(NOTICE) in page, (document.filename, page[-200:])


@pytest.mark.parametrize("variant", CASE_VARIANTS)
@pytest.mark.parametrize("index", range(len(CASES.submissions)))
def test_five_lines_fit_the_application_and_the_loss_run(index: int, variant: Variant) -> None:
    submission = CASES.submissions[index]
    documents = render_documents(DATASET, submission, variant, notice=NOTICE)
    application = documents[0]
    first_page = _pages(application)[0]
    for line in submission.lines:
        assert f.LINE_NAMES[line].lower() in first_page
    day = f.date_long if variant.application == "plain" else f.date_us
    assert day(submission.effective_date).lower() in first_page
    for document in documents:
        if document.kind == "application" or document.layout == "pdf_table":
            wide = document.layout == "pdf_table"
            right = (792.0 if wide else 612.0) - 46.0
            assert _overprinted(document, right) == [], document.filename
    # Every label is still printed where it says.
    for document in documents:
        pages = _pages(document)
        for label in document.labels:
            assert label.page is not None
            assert _squash(label.text) in pages[label.page - 1], (document.filename, label)


def test_the_overflow_the_fix_is_for_is_caught() -> None:
    """Without the wrap, five lines in a box run into the next box: the check sees it."""
    from uw_synth.documents.pdf import PdfWriter

    pdf = PdfWriter("check")
    text = ", ".join(f.LINE_NAMES[line] for line in sorted(FIVE_LINES))
    pdf.put(50, text, size=9.5)
    pdf.put(310, "02/01/2027", size=9.5)
    document = RenderedDocument(
        kind="other",
        layout="check",
        filename="check.pdf",
        content_type="application/pdf",
        data=pdf.finish(),
        labels=[],
        submission_reference=None,
    )
    assert _overprinted(document, 566.0)


def test_a_notice_needs_pdfs() -> None:
    variant = CASE_VARIANTS[0].model_copy(update={"loss_run": "xlsx_flat"})
    with pytest.raises(ValueError, match="PDF"):
        render_documents(DATASET, CASES.submissions[0], variant, notice=NOTICE)


def test_rendering_the_cases_is_deterministic() -> None:
    again = render_cases(load_cases.__wrapped__())
    assert [e.data for e in again] == [e.data for e in EMAILS]


def test_the_answer_key_carries_what_was_planted_and_the_sources() -> None:
    key = answer_key(CASES, EMAILS)
    assert [k["submissions"] for k in key] == [[s.reference] for s in CASES.submissions]
    for entry in key:
        (reference,) = entry["submissions"]
        assert len(entry["planted"]) == len([p for p in CASES.planted if p.case == reference])
        assert len(entry["sources"]) == len([s for s in CASES.sources if s.case == reference])
        assert entry["documents"] and all(d["labels"] for d in entry["documents"])
    json.dumps(key)


def _entry_by_hand(email: RenderedEmail) -> dict[str, Any]:
    """A case's entry spelled out field by field, as the writer built it before it shared
    the sample inbox's serialization (`RenderedEmail.answer_key_entry`): what it is held to."""
    (reference,) = email.submission_references
    return {
        "email": email.filename,
        "expected": email.expected,
        "submissions": [reference],
        "documents": [
            {
                "filename": d.filename,
                "kind": d.kind,
                "layout": d.layout,
                "submission": d.submission_reference,
                "labels": [
                    {
                        "field": label.field,
                        "value": label.value,
                        "page": label.page,
                        "cell": label.cell,
                        "text": label.text,
                    }
                    for label in d.labels
                ],
            }
            for d in email.documents
        ],
        "planted": [
            {
                "application_says": p.application_says,
                "public_source_says": p.public_source_says,
                "url": p.url,
                "why_it_matters": p.why_it_matters,
            }
            for p in CASES.planted
            if p.case == reference
        ],
        "sources": [
            {"fact": s.fact, "url": s.url, "read_on": s.read_on.isoformat()}
            for s in CASES.sources
            if s.case == reference
        ],
    }


def test_a_case_entry_is_the_emails_entry_then_what_was_planted_and_the_sources() -> None:
    key = answer_key(CASES, EMAILS)
    by_hand = [_entry_by_hand(email) for email in EMAILS]
    assert key == by_hand
    # As text, so the order of the keys counts: the shared ones first, then the case's own.
    assert json.dumps(key, indent=2) == json.dumps(by_hand, indent=2)
    for email, entry in zip(EMAILS, key, strict=True):
        assert list(entry) == [*email.answer_key_entry(), "planted", "sources"]
        assert {d["submission"] for d in entry["documents"]} == set(email.submission_references)
        assert entry["planted"] and entry["sources"]


def test_the_cases_write_their_answer_key_beside_their_emails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("sys.argv", ["uw-synth-real", "--out", str(tmp_path)])
    main()
    by_hand = [_entry_by_hand(email) for email in EMAILS]
    assert (tmp_path / "answer_key.json").read_text() == json.dumps(by_hand, indent=2) + "\n"
    assert sorted(p.name for p in tmp_path.glob("*.eml")) == sorted(e.filename for e in EMAILS)


# -- the header that marks a submission simulated (depth contract A20) ------------------------


def test_every_case_email_carries_the_simulated_header_and_no_sample_inbox_email_does() -> None:
    from email import message_from_bytes, policy

    from uw_synth.cli import sample_inbox
    from uw_synth.documents.package import SIMULATED_HEADER

    def header(data: bytes) -> str | None:
        found = message_from_bytes(data, policy=policy.default).get(SIMULATED_HEADER)
        return None if found is None else str(found)

    assert [header(email.data) for email in EMAILS] == ["yes"] * len(EMAILS)
    inbox = sample_inbox(generate(count=58), 50)
    assert inbox and all(header(email.data) is None for email in inbox)
