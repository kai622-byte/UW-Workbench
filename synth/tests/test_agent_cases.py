"""The four casualty cases for the underwriter agent (depth contract section 17, "The synthetic
world"): they load, keep the standing rules for everything invented, carry nothing of a rating
worksheet, render marked simulated, every expected finding's words are where it says, every
answer-key item is kept or struck, and the cases stay out of the generated book and the sample
inbox."""

from __future__ import annotations

import io
import json
import re
import sys
from collections import defaultdict
from email import message_from_bytes, policy
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from pydantic import ValidationError
from pypdf import PdfReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from uw_synth import depth, generate, vocab
from uw_synth.cases import (
    AGENT_CASE_VARIANTS,
    AGENT_CASES_FILE,
    AGENT_NOTICE,
    Expected,
    Side,
    load_agent_cases,
    load_cases,
    main,
    render_agent_cases,
)
from uw_synth.depth import vin_is_valid, year_code
from uw_synth.documents import RenderedDocument
from uw_synth.documents.package import SIMULATED_HEADER

CASES = load_agent_cases()
REFERENCES = [s.reference for s in CASES.submissions]
EMAILS = render_agent_cases()

# The pack's answer keys: how many "must-catch" items each case has (13, 13, 14 and 10).
ANSWER_KEY_ITEMS = dict(zip(REFERENCES, (13, 13, 14, 10), strict=True))

# The seed's brokers (api/app/seed/__main__.py defaults), as in test_real_business_cases.py.
SEED_SEED = 20261114
SEED_COUNT = 50


def _squash(text: str) -> str:
    """Whitespace collapsed, case kept: a quote is checked against its page as written."""
    return re.sub(r"\s+", " ", text).strip()


def _pages(document: RenderedDocument) -> list[str]:
    return [_squash(p.extract_text()) for p in PdfReader(io.BytesIO(document.data)).pages]


def _message(data: bytes) -> EmailMessage:
    message = message_from_bytes(data, policy=policy.default)
    assert isinstance(message, EmailMessage)
    return message


def _body(data: bytes) -> str:
    part = _message(data).get_body(preferencelist=("plain",))
    assert part is not None
    return _squash(str(part.get_content()))


def _rendered_pages() -> dict[tuple[str, str], list[str]]:
    """Per case and document kind, the text of each page; the broker's email is one page."""
    pages: dict[tuple[str, str], list[str]] = defaultdict(list)
    for reference, email in zip(REFERENCES, EMAILS, strict=True):
        pages[(reference, "email")].append(_body(email.data))
        for document in email.documents:
            pages[(reference, document.kind)] += _pages(document)
    return dict(pages)


PAGES = _rendered_pages()


# -- the file ------------------------------------------------------------------------------


def test_the_cases_load_and_every_id_resolves() -> None:
    assert len(CASES.submissions) == 4
    assert len(set(REFERENCES)) == 4
    brokers = {b.id: b for b in CASES.brokers}
    insureds = {i.id for i in CASES.insureds}
    for s in CASES.submissions:
        assert s.insured_id in insureds
        assert s.producer_id in {p.id for p in brokers[s.broker_id].producers}
        assert set(s.lines) == {
            "general_liability", "commercial_auto", "workers_compensation", "excess"
        }  # fmt: skip
    for entries in (CASES.expected, CASES.struck, CASES.public_record, CASES.invented):
        assert {e.case for e in entries} <= set(REFERENCES)
    assert {e.case for e in CASES.expected} == set(REFERENCES)
    assert {e.case for e in CASES.invented} == set(REFERENCES)


def test_every_case_is_sent_by_a_producer_the_seed_knows() -> None:
    """So intake matches the sender, as for the real-business cases."""
    seeded = generate(seed=SEED_SEED, count=SEED_COUNT).brokers
    producers = {p.email.lower(): (b, p) for b in seeded for p in b.producers}
    brokers = {b.id: b for b in CASES.brokers}
    for s in CASES.submissions:
        sender = s.email.sender.lower()
        assert sender in producers, s.reference
        seeded_broker, seeded_producer = producers[sender]
        assert brokers[s.broker_id].model_dump() == seeded_broker.model_dump()
        assert s.producer_id == seeded_producer.id


# -- the standing rules, for everything invented ------------------------------------------


def _book_text() -> str:
    return json.dumps(
        [
            [b.model_dump(mode="json") for b in CASES.brokers],
            [i.model_dump(mode="json") for i in CASES.insureds],
            [s.model_dump(mode="json") for s in CASES.submissions],
            [p.model_dump(mode="json") for p in CASES.public_record],
        ]
    )


def test_tax_ids_phones_domains_and_addresses_are_invented() -> None:
    for insured in CASES.insureds:
        assert insured.tax_id.startswith("00-")
    for s in CASES.submissions:
        for named in s.named_insureds:
            assert named.tax_id is None or named.tax_id.startswith("00-")
    text = _book_text()
    phones = re.findall(r"\(?\b\d{3}\)?[ .-]\d{3}-\d{4}\b", text)
    assert phones
    for phone in phones:
        assert re.search(r"555-01\d\d$", phone), phone
    domains = re.findall(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)", text)
    assert domains
    for domain in domains:
        assert domain.endswith(".example"), domain
    for record in CASES.public_record:
        host = urlsplit(record.address).hostname or ""
        assert record.address.startswith("https://") and host.endswith(".example"), record
    for url in re.findall(r"https?://[^\s\"']+", text):
        assert (urlsplit(url).hostname or "").endswith(".example"), url


def test_carriers_and_class_codes_are_the_synthetic_worlds() -> None:
    carriers = set(vocab.PRIOR_CARRIERS)
    classes = _class_tables()
    unclassed = set()
    for s in CASES.submissions:
        assert s.prior_carrier in carriers
        assert {u.carrier for u in s.underlying} <= carriers
        assert {loss.carrier for loss in s.losses} <= carriers
        assert {p.carrier for p in s.loss_periods} <= carriers
        for e in s.exposures:
            if e.class_code is not None:
                assert classes.get((e.line, e.class_code)) == e.class_description, e
            elif e.class_description is not None:
                unclassed.add(e.class_description)
            # No bureau's code: a class with no code in our tables is described in our words.
            assert not re.search(r"\b\d{4}\b", e.class_description or ""), e
    # Only these have no class in the synthetic world's tables (listed in the report).
    assert unclassed == UNCLASSED


def _class_tables() -> dict[tuple[str, str], str]:
    """Our own general liability classes (every profile's) and workers compensation classes."""
    gl = {
        ("general_liability", c.code): c.description
        for profile in [*vocab.PROFILES, *(s.profile for s in vocab.SUB_INDUSTRIES)]
        for c in profile.gl_classes
    }
    return gl | {(r.line, r.code): r.description for r in depth.class_rows()}


UNCLASSED = {
    "Injection-molded plastic components",
    "Plastics molding plant staff",
    "Wholesale food and restaurant supply distribution",
    "Warehouse and distribution staff",
    "Hotel staff, all other",
    "Property managers and leasing staff",
}


def test_an_industry_the_synthetic_world_knows_carries_one_of_its_sic_codes() -> None:
    subs = {s.profile.naics: s for s in vocab.SUB_INDUSTRIES}
    for insured in CASES.insureds:
        sub = subs.get(insured.industry_code)
        if sub is None:
            assert insured.sic_code is None, insured.legal_name
        else:
            assert insured.sic_code in sub.sic_codes, insured.legal_name


def test_references_are_in_the_synthetic_form_and_apart_from_the_book() -> None:
    for reference in REFERENCES:
        assert re.fullmatch(r"SUB-2026-091\d\d", reference), reference


def test_every_vin_is_invented_with_a_valid_check_digit_and_year() -> None:
    vehicles = [v for s in CASES.submissions for v in s.vehicles]
    assert len(vehicles) == len({v.vin for v in vehicles})
    invented = set(depth._WMI.values())  # our own manufacturer prefixes, never a real maker's
    for vehicle in vehicles:
        assert vin_is_valid(vehicle.vin), vehicle.vin
        assert vehicle.vin[:3] in invented, vehicle.vin
        assert vehicle.vin[9] == year_code(vehicle.model_year), vehicle.vin
        assert vehicle.make  # real makers' names, chosen from the pack's schedules


def test_nothing_of_a_rating_worksheet_is_carried() -> None:
    """No premium, experience modification, schedule credit or debit, loss pick or layer price."""
    for s in CASES.submissions:
        assert all(u.premium is None for u in s.underlying), s.reference
    words = re.compile(
        r"premium|experience mod|\bmod\b|schedule (credit|debit)|loss pick|indicat|rate relief",
        re.IGNORECASE,
    )
    for s in CASES.submissions:
        assert not words.search(s.email.body), s.reference
    for email in EMAILS:
        for document in email.documents:
            for page in _pages(document):
                assert "premium" not in page.lower() or document.kind == "application", (
                    document.filename
                )


# -- rendered ---------------------------------------------------------------------------------


def test_every_case_renders_as_an_email_of_pdfs_with_the_header() -> None:
    assert [e.submission_references for e in EMAILS] == [[r] for r in REFERENCES]
    for email in EMAILS:
        assert "(simulated)" in str(_message(email.data)["Subject"])
        assert _squash("Simulated for demonstration.") in _body(email.data)
        assert str(_message(email.data).get(SIMULATED_HEADER)) == "yes"
        assert email.documents
        assert all(d.content_type == "application/pdf" for d in email.documents)


@pytest.mark.parametrize("index", range(4))
def test_every_page_says_it_is_simulated(index: int) -> None:
    for document in EMAILS[index].documents:
        for page in _pages(document):
            assert _squash(AGENT_NOTICE) in page, (document.filename, page[-200:])


def test_the_premium_column_is_empty_on_every_application() -> None:
    """The application prints a premium column for underlying insurance; it stays empty."""
    for email in EMAILS:
        (application,) = [d for d in email.documents if d.kind == "application"]
        assert not [label for label in application.labels if label.field.endswith(".premium")]


def test_rendering_the_cases_is_deterministic() -> None:
    again = render_agent_cases(load_agent_cases.__wrapped__())
    assert [e.data for e in again] == [e.data for e in EMAILS]


def test_every_case_takes_the_detailed_loss_run_and_both_application_styles() -> None:
    assert {v.loss_run for v in AGENT_CASE_VARIANTS} == {"pdf_detail"}
    assert {v.application for v in AGENT_CASE_VARIANTS} == {"plain", "boxed"}
    for email in EMAILS:
        (loss_run,) = [d for d in email.documents if d.kind == "loss_run"]
        assert loss_run.layout == "pdf_detail"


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


@pytest.mark.parametrize("index", range(4))
def test_nothing_overprints_on_the_application_or_the_loss_run(index: int) -> None:
    """No text runs into the next or past the margin: a long description, above all."""
    for document in EMAILS[index].documents:
        if document.kind not in ("application", "loss_run"):
            continue
        right = 612.0 - 46.0
        found = []
        for runs in _runs(document):
            for i, (left, end, y, text) in enumerate(runs):
                if end > right + 0.5:
                    found.append((text, "the right margin"))
                for left2, end2, y2, text2 in runs[i + 1 :]:
                    if abs(y - y2) < 1 and left < end2 - 0.5 and left2 < end - 0.5:
                        found.append((text, text2))
        assert found == [], document.filename


# -- expected, struck and the public record ------------------------------------------------


def test_every_side_in_a_document_is_on_a_rendered_page_of_that_document() -> None:
    for expected in CASES.expected:
        for side in expected.sides:
            if side.document is None:
                continue
            pages = PAGES.get((expected.case, side.document), [])
            assert pages, (expected.case, side.document)
            assert any(_squash(side.words) in page for page in pages), (expected.case, side)


def test_a_documents_finding_has_both_sides_on_the_submissions_pages() -> None:
    groups = defaultdict(list)
    for expected in CASES.expected:
        groups[expected.group].append(expected)
        if expected.group == "documents":
            assert all(side.document for side in expected.sides), expected
        else:
            assert any(side.public_record for side in expected.sides), expected
    assert groups["documents"] and groups["public_record"]


def test_every_public_record_side_is_in_its_entry() -> None:
    entries = {(p.case, p.address): p for p in CASES.public_record}
    for expected in CASES.expected:
        for side in expected.sides:
            if side.public_record is None:
                continue
            entry = entries.get((expected.case, side.public_record))
            assert entry is not None, (expected.case, side.public_record)
            assert (urlsplit(entry.address).hostname or "").endswith(".example")
            assert _squash(side.words) in _squash(entry.text), (expected.case, side)


def test_every_public_record_says_first_that_it_is_simulated() -> None:
    for entry in CASES.public_record:
        assert entry.text.splitlines()[0].startswith("Simulated public record"), entry.address
        assert entry.title


def test_the_public_record_is_rendered_into_no_document() -> None:
    """It is played only by the stand-in, as what a search returned: never in the submission."""
    for expected in CASES.expected:
        if expected.group != "public_record":
            continue
        for side in expected.sides:
            if side.public_record is None:
                continue
            for (case, _kind), pages in PAGES.items():
                if case == expected.case:
                    assert not any(_squash(side.words) in page for page in pages), side


def test_no_expected_finding_carries_a_verdict() -> None:
    """Price, rate, credit, appetite, grade, referral, a recommendation and a survey are
    always struck (plan section 14, point 25; depth contract A13)."""
    verdict = re.compile(
        r"premium|\brate\b|credit|debit|experience mod|appetite|\brefer|declin|\bquot|"
        r"\btier\b|grade|survey|attachment|recommend|adequa|should",
        re.IGNORECASE,
    )
    for expected in CASES.expected:
        assert not verdict.search(expected.statement), (expected.case, expected.items)


def test_a_finding_from_the_public_record_is_an_outside_discrepancy() -> None:
    for expected in CASES.expected:
        if expected.group == "public_record":
            assert expected.kind == "outside_discrepancy", expected


def test_the_models_refuse_a_side_or_finding_that_would_check_anything() -> None:
    public = {"label": "a", "public_record": "https://x.example/a", "words": "w"}
    document = {"label": "b", "document": "email", "words": "v"}
    for side in (
        {"label": "a", "words": "w"},  # no source
        {**public, "document": "email"},  # two sources
        {**document, "words": "   "},  # blank words are on every page
        {**document, "words": ""},
        {"label": "a", "public_record": "", "words": "w"},
    ):
        with pytest.raises(ValidationError):
            Side.model_validate(side)
    finding = {
        "case": "SUB-2026-09101", "items": [1], "line": None, "field": None,
        "statement": "s", "sides": [public, document],
    }  # fmt: skip
    for wrong in (
        {"group": "documents", "kind": "outside_discrepancy"},  # a public side in "documents"
        {"group": "public_record", "kind": "left_out"},  # A14: only an outside discrepancy
        {"group": "public_record", "kind": "outside_discrepancy", "sides": [document]},
    ):
        with pytest.raises(ValidationError):
            Expected.model_validate({**finding, **wrong})
    Expected.model_validate({**finding, "group": "public_record", "kind": "outside_discrepancy"})


def test_make_agent_cases_writes_the_four_emails_and_clears_old_ones(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "sub-2026-09199.eml").write_bytes(b"an old render")
    monkeypatch.setattr(sys, "argv", ["uw-synth-real", "--agent-cases", "--out", str(tmp_path)])
    main()
    written = sorted(p.name for p in tmp_path.iterdir())
    assert written == sorted(e.filename for e in EMAILS)
    assert [(tmp_path / e.filename).read_bytes() for e in EMAILS] == [e.data for e in EMAILS]


def test_kept_and_struck_together_are_the_answer_keys_items() -> None:
    for reference, count in ANSWER_KEY_ITEMS.items():
        kept = {i for e in CASES.expected if e.case == reference for i in e.items}
        struck = {s.item for s in CASES.struck if s.case == reference}
        assert kept | struck == set(range(1, count + 1)), reference
    assert sum(ANSWER_KEY_ITEMS.values()) == 50


def test_the_sound_account_keeps_a_short_list() -> None:
    """Case 4 is the sound account: one item kept, nothing adverse invented."""
    sound = REFERENCES[3]
    assert {i for e in CASES.expected if e.case == sound for i in e.items} == {5}


def test_every_expected_finding_concerns_a_line_the_case_asks_for() -> None:
    lines = {s.reference: set(s.lines) for s in CASES.submissions}
    for expected in CASES.expected:
        assert expected.line is None or expected.line in lines[expected.case], expected


# -- kept apart --------------------------------------------------------------------------------


def test_the_cases_are_in_no_generated_book_and_no_sample_inbox() -> None:
    from uw_synth.cli import sample_inbox

    names = {i.legal_name for i in CASES.insureds}
    for seed, count in ((SEED_SEED, SEED_COUNT), (20261114, 58)):
        book = generate(seed=seed, count=count)
        assert not names & {i.legal_name for i in book.insureds}
        assert not set(REFERENCES) & {s.reference for s in book.submissions}
        assert not set(REFERENCES) & {s.reference for s in book.history}
    inbox = sample_inbox(generate(count=58), 50)
    assert inbox
    for email in inbox:
        assert not set(REFERENCES) & set(email.submission_references)
        assert not any(name.encode() in email.data for name in names)


def test_the_two_case_files_do_not_share_a_submission_or_insured() -> None:
    real = load_cases()
    assert not {s.reference for s in real.submissions} & set(REFERENCES)
    assert not {i.legal_name for i in real.insureds} & {i.legal_name for i in CASES.insureds}
    assert AGENT_CASES_FILE.name == "agent-cases.json"
