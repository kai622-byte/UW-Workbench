"""A broker of record letter (generator 0.6.1; whole-path 10.3, B1): the insured, on its
own letterhead, naming a broker for some lines in place of another. Our own wording; no
standard form is reproduced. Nothing on it is read for values: a person records it."""

from __future__ import annotations

from uw_synth.documents.formats import slug
from uw_synth.documents.model import PDF, RenderedDocument
from uw_synth.documents.pdf import MARGIN, PdfWriter
from uw_synth.models import Dataset, Submission

_LINE_WORDS = {
    "general_liability": "general liability",
    "commercial_auto": "commercial auto",
    "workers_compensation": "workers compensation",
    "excess": "excess liability",
    "property": "commercial property",
}


def _wrap(text: str, width: int = 92) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in text.split():
        if current and len(current) + 1 + len(word) > width:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    if current:
        lines.append(current)
    return lines


def render_broker_of_record_letter(dataset: Dataset, submission: Submission) -> RenderedDocument:
    letter = submission.letter
    if letter is None:
        raise ValueError(f"{submission.reference} carries no broker of record letter")
    insured = next(i for i in dataset.insureds if i.id == submission.insured_id)
    brokers = {b.id: b for b in dataset.brokers}
    to_broker, from_broker = brokers[letter.to_broker_id], brokers[letter.from_broker_id]
    words = [_LINE_WORDS[x] for x in letter.lines]
    lines = words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]
    address = insured.mailing_address

    pdf = PdfWriter(f"Broker of record letter - {insured.legal_name}")
    # The letterhead: the insured's name and address, ruled off.
    pdf.line(insured.legal_name, size=15, bold=True)
    pdf.line(f"{address.street}, {address.city}, {address.state} {address.postal_code}", size=9)
    pdf.rule(gap=22)
    pdf.line(f"{letter.letter_date:%B %-d, %Y}", size=10)
    pdf.down(10)
    pdf.line("To the commercial underwriting department", size=10)
    pdf.down(6)
    pdf.line(f"Re: Broker of record for {insured.legal_name}", size=10, bold=True)
    pdf.down(10)
    body = [
        (
            f"{insured.legal_name} appoints {to_broker.name} as its sole broker of record for "
            f"its {lines} insurance, from the date of this letter."
        ),
        (
            f"This appointment takes the place of {from_broker.name} for those lines, and "
            "withdraws any earlier appointment for them. It does not change any policy now "
            "in force."
        ),
        (
            f"{to_broker.name} may obtain information about our account and negotiate terms "
            "on our behalf. Please direct all correspondence about these lines to them."
        ),
    ]
    for paragraph in body:
        for text in _wrap(paragraph):
            pdf.line(text, size=10)
        pdf.down(8)
    pdf.down(10)
    pdf.line("Sincerely,", size=10)
    pdf.down(8)
    # The signature: the signer's name in a slanted hand above the printed name.
    pdf.canvas.setFont("Helvetica-Oblique", 14)
    pdf.canvas.drawString(MARGIN, pdf.y, letter.signed_by)
    pdf.down(8)
    pdf.canvas.setLineWidth(0.5)
    pdf.canvas.line(MARGIN, pdf.y, MARGIN + 200, pdf.y)
    pdf.down(14)
    pdf.line(letter.signed_by, size=10)
    pdf.line(f"{letter.signer_title}, {insured.legal_name}", size=10)

    return RenderedDocument(
        kind="broker_of_record_letter",
        layout="pdf",
        filename=f"{slug(insured.legal_name)}_broker_of_record_letter.pdf",
        content_type=PDF,
        data=pdf.finish(),
        labels=[],
        submission_reference=submission.reference,
    )
