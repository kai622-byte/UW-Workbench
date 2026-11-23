"""Put the documents in a broker's email, the way a submission really arrives.

Four kinds of email, enough to exercise intake:

- a new submission with its whole package attached;
- a new submission with the loss runs "to follow", and the follow-up that brings them;
- one email that carries two submissions;
- an email that is not a submission at all.

Everything is a pure function of the dataset: no clock, no global random state.
"""

from __future__ import annotations

import random
from datetime import timedelta
from email.message import EmailMessage
from email.utils import format_datetime
from typing import Literal

from uw_synth.documents.application import render_application
from uw_synth.documents.formats import slug
from uw_synth.documents.loss_run import render_loss_run
from uw_synth.documents.model import (
    APPLICATION_STYLES,
    LOSS_RUN_LAYOUTS,
    SCHEDULE_FORMATS,
    SOV_FORMATS,
    LossRunLayout,
    RenderedDocument,
    RenderedEmail,
    Variant,
)
from uw_synth.documents.schedules import render_named_insured_schedule, render_vehicle_schedule
from uw_synth.documents.sov import render_statement_of_values
from uw_synth.generator import INBOX
from uw_synth.models import Broker, Dataset, Insured, Producer, Submission


def default_variant(dataset: Dataset, submission: Submission) -> Variant:
    rng = random.Random(f"{dataset.seed}:documents:{submission.reference}")
    return Variant(
        application=rng.choice(APPLICATION_STYLES),
        statement_of_values=rng.choice(SOV_FORMATS),
        loss_run=rng.choice(DEFAULT_LOSS_RUN_LAYOUTS),
        # Drawn after the first three, so those are as they were before 0.6.0.
        named_insured_schedule=rng.choice(SCHEDULE_FORMATS),
        vehicle_schedule=rng.choice(SCHEDULE_FORMATS),
    )


# Most loss runs a broker sends give their policy periods by line (the two PDF layouts);
# one in three is a spreadsheet that does not, so "Loss run needs to be by line of
# business" is still seen.
DEFAULT_LOSS_RUN_LAYOUTS: tuple[LossRunLayout, ...] = (
    "pdf_table", "pdf_table", "pdf_detail", "pdf_detail", "xlsx_flat", "xlsx_block",
)  # fmt: skip


def cycled_variant(index: int) -> Variant:
    """Layouts in rotation, so a test set covers every one evenly."""
    return Variant(
        application=APPLICATION_STYLES[index % len(APPLICATION_STYLES)],
        statement_of_values=SOV_FORMATS[index % len(SOV_FORMATS)],
        loss_run=LOSS_RUN_LAYOUTS[index % len(LOSS_RUN_LAYOUTS)],
        named_insured_schedule=SCHEDULE_FORMATS[index % len(SCHEDULE_FORMATS)],
        vehicle_schedule=SCHEDULE_FORMATS[(index + 1) % len(SCHEDULE_FORMATS)],
    )


def _parties(dataset: Dataset, submission: Submission) -> tuple[Insured, Broker, Producer]:
    insured = next(i for i in dataset.insureds if i.id == submission.insured_id)
    broker = next(b for b in dataset.brokers if b.id == submission.broker_id)
    producer = next(p for p in broker.producers if p.id == submission.producer_id)
    return insured, broker, producer


def render_documents(
    dataset: Dataset,
    submission: Submission,
    variant: Variant | None = None,
    *,
    notice: str | None = None,
) -> list[RenderedDocument]:
    """The application, a statement of values for property, a schedule of named insureds
    and one of vehicles where the submission has them, and the loss run. A `notice` is
    printed on every page of every document; it needs a variant of PDFs only."""
    variant = variant or default_variant(dataset, submission)
    insured, broker, producer = _parties(dataset, submission)
    retailer = next((b for b in dataset.brokers if b.id == submission.retail_broker_id), None)
    name = slug(insured.legal_name)
    received = submission.email.received_at.date()
    sov_extension = "pdf" if variant.statement_of_values == "pdf" else "xlsx"
    loss_extension = "pdf" if variant.loss_run.startswith("pdf") else "xlsx"
    # Loss runs are a few days old by the time the broker forwards them; the generator
    # gives each policy period that valuation date.
    valued = next(
        (p.valuation_date for p in submission.loss_periods if p.valuation_date),
        received - timedelta(days=5),
    )
    documents = [
        render_application(
            submission,
            insured,
            broker,
            producer,
            variant.application,
            f"{name}_application.pdf",
            retailer=retailer,
            notice=notice,
        ),
    ]
    # A statement of values comes only with property: it schedules what is insured.
    if "property" in submission.lines:
        documents.append(
            render_statement_of_values(
                submission,
                insured,
                variant.statement_of_values,
                received,
                f"{name}_statement_of_values.{sov_extension}",
                notice=notice,
            )
        )
    if submission.named_insured_schedule:
        documents.append(
            render_named_insured_schedule(
                submission,
                insured,
                variant.named_insured_schedule,
                received,
                f"{name}_named_insureds.{variant.named_insured_schedule}",
                notice=notice,
            )
        )
    if submission.vehicles:
        documents.append(
            render_vehicle_schedule(
                submission,
                insured,
                variant.vehicle_schedule,
                received,
                f"{name}_vehicle_schedule.{variant.vehicle_schedule}",
                notice=notice,
            )
        )
    documents.append(
        render_loss_run(
            submission,
            insured,
            variant.loss_run,
            valued,
            f"{name}_loss_runs.{loss_extension}",
            notice=notice,
        )
    )
    return documents


# Written into every email of the demonstration cases that name real businesses (depth
# contract A20), and into no other; intake opens a submission from it marked simulated.
SIMULATED_HEADER = "X-Workbench-Simulated"


def _eml(
    *,
    sender: tuple[str, str],
    subject: str,
    body: str,
    message_id: str,
    sent: object,
    documents: list[RenderedDocument],
    in_reply_to: str | None = None,
    simulated: bool = False,
) -> bytes:
    message = EmailMessage()
    message["From"] = f"{sender[0]} <{sender[1]}>"
    message["To"] = INBOX
    message["Subject"] = subject
    message["Date"] = format_datetime(sent)  # type: ignore[arg-type]
    message["Message-ID"] = message_id
    if simulated:
        message[SIMULATED_HEADER] = "yes"
    if in_reply_to:
        message["In-Reply-To"] = in_reply_to
        message["References"] = in_reply_to
    message.set_content(body)
    for document in documents:
        maintype, subtype = document.content_type.split("/", 1)
        message.add_attachment(
            document.data, maintype=maintype, subtype=subtype, filename=document.filename
        )
    # The MIME boundary is random by default; derive it from the message instead.
    message.set_boundary(f"=={slug(message_id)[:40]}==")
    return message.as_bytes()


def render_email(
    dataset: Dataset,
    submission: Submission,
    variant: Variant | None = None,
    *,
    notice: str | None = None,
    simulated: bool = False,
) -> RenderedEmail:
    """The broker's email for a new submission, complete package attached; `notice` as in
    `render_documents`. `simulated` writes `SIMULATED_HEADER` (the real-business cases)."""
    _, _, producer = _parties(dataset, submission)
    documents = render_documents(dataset, submission, variant, notice=notice)
    email = submission.email
    return RenderedEmail(
        filename=f"{submission.reference.lower()}.eml",
        data=_eml(
            sender=(producer.name, email.sender),
            subject=email.subject,
            body=email.body,
            message_id=email.message_id,
            sent=email.received_at,
            documents=documents,
            simulated=simulated,
        ),
        message_id=email.message_id,
        expected="new_submission",
        submission_references=[submission.reference],
        documents=documents,
    )


def render_late_loss_run(
    dataset: Dataset,
    submission: Submission,
    variant: Variant | None = None,
    *,
    threaded: bool = True,
) -> tuple[RenderedEmail, RenderedEmail]:
    """The submission without its loss runs, then the reply that brings them. With
    `threaded` false the loss runs come in a new email, not a reply, so only its content
    ties it to the submission."""
    insured, _, producer = _parties(dataset, submission)
    documents = render_documents(dataset, submission, variant)
    first_documents = [d for d in documents if d.kind != "loss_run"]
    late_documents = [d for d in documents if d.kind == "loss_run"]
    email = submission.email
    body = email.body.replace(
        "The application, statement of values and five years of loss runs are attached.",
        "The application and statement of values are attached. "
        "Loss runs are on order from the carrier and will follow.",
    )
    first = RenderedEmail(
        filename=f"{submission.reference.lower()}.eml",
        data=_eml(
            sender=(producer.name, email.sender),
            subject=email.subject,
            body=body,
            message_id=email.message_id,
            sent=email.received_at,
            documents=first_documents,
        ),
        message_id=email.message_id,
        expected="new_submission",
        submission_references=[submission.reference],
        documents=first_documents,
    )
    follow_id = email.message_id.replace("<", "<followup-" if threaded else "<lossruns-")
    follow_up = RenderedEmail(
        filename=f"{submission.reference.lower()}_follow_up"
        + ("" if threaded else "_new_thread")
        + ".eml",
        data=_eml(
            sender=(producer.name, email.sender),
            subject=f"RE: {email.subject}" if threaded else f"Loss runs - {insured.legal_name}",
            body=(
                f"Hello,\n\nThe loss runs for {insured.legal_name} came in from "
                f"{submission.prior_carrier} this morning. They are attached.\n\n"
                f"Thanks,\n{producer.name.split(' ')[0]}"
            ),
            message_id=follow_id,
            sent=email.received_at + timedelta(days=2, hours=3),
            documents=late_documents,
            in_reply_to=email.message_id if threaded else None,
        ),
        message_id=follow_id,
        expected="follow_up",
        submission_references=[submission.reference],
        documents=late_documents,
    )
    return first, follow_up


def render_combined(dataset: Dataset, first: Submission, second: Submission) -> RenderedEmail:
    """One email from one producer carrying two separate submissions."""
    insured_a, broker, producer = _parties(dataset, first)
    insured_b, _, _ = _parties(dataset, second)
    documents = render_documents(dataset, first) + render_documents(dataset, second)
    message_id = first.email.message_id.replace("<", "<combined-")
    body = (
        "Hello,\n\n"
        "Two new accounts for you in one email, both attached:\n\n"
        f"1. {insured_a.legal_name}, effective {first.effective_date:%m/%d/%Y}\n"
        f"2. {insured_b.legal_name}, effective {second.effective_date:%m/%d/%Y}\n\n"
        "Each has its application, statement of values and loss runs. They are unrelated "
        "insureds, so please set them up as separate submissions.\n\n"
        f"Thanks,\n{producer.name.split(' ')[0]}\n\n{producer.name}\n{broker.name}\n"
        f"{producer.phone}"
    )
    return RenderedEmail(
        filename=f"{first.reference.lower()}_and_{second.reference.lower()}.eml",
        data=_eml(
            sender=(producer.name, producer.email),
            subject=f"Two new submissions: {insured_a.legal_name} and {insured_b.legal_name}",
            body=body,
            message_id=message_id,
            sent=first.email.received_at,
            documents=documents,
        ),
        message_id=message_id,
        expected="new_submission",
        submission_references=[first.reference, second.reference],
        documents=documents,
    )


def render_unrelated(dataset: Dataset) -> RenderedEmail:
    """An email to the submissions inbox that is not a submission."""
    broker = dataset.brokers[0]
    producer = broker.producers[0]
    message_id = f"<newsletter-{dataset.seed}@{broker.email_domain}>"
    sent = dataset.submissions[0].email.received_at
    return RenderedEmail(
        filename="unrelated_newsletter.eml",
        data=_eml(
            sender=(producer.name, producer.email),
            subject=f"{broker.name}: holiday office hours and a new team member",
            body=(
                "Hello all,\n\n"
                "A quick note that our offices close early on the last Friday of the month. "
                "We are also pleased to welcome a new account manager to the commercial team.\n\n"
                "There is nothing to action in this message.\n\n"
                f"Best regards,\n{producer.name}\n{broker.name}"
            ),
            message_id=message_id,
            sent=sent,
            documents=[],
        ),
        message_id=message_id,
        expected="unrelated",
        submission_references=[],
        documents=[],
    )


FORWARDER = ("Odile Fairweather", "odile.fairweather@quillfeather.example")


def forward(
    original: RenderedEmail,
    style: Literal["outlook", "gmail", "attachment"],
    forwarder: tuple[str, str] = FORWARDER,
) -> RenderedEmail:
    """`original` as someone forwarded it to the submissions inbox an hour after it came:
    inline, the way Outlook or Gmail writes a forward, or attached whole."""
    import email as email_package
    from email import policy
    from email.utils import parsedate_to_datetime

    message = email_package.message_from_bytes(original.data, policy=policy.default)
    assert isinstance(message, EmailMessage)
    sent = parsedate_to_datetime(str(message["Date"]))
    subject = str(message["Subject"])
    body_part = message.get_body(preferencelist=("plain",))
    body = str(body_part.get_content()) if body_part else ""
    note = "Forwarding this to the submissions inbox.\n\n"
    if style == "outlook":
        header = (
            "________________________________\n"
            f"From: {message['From']}\n"
            f"Sent: {sent:%A, %B} {sent.day}, {sent:%Y %I:%M %p}\n"
            f"To: {message['To']}\n"
            f"Subject: {subject}\n"
        )
        prefix = "FW: "
    else:
        header = (
            "---------- Forwarded message ---------\n"
            f"From: {message['From']}\n"
            f"Date: {sent:%a, %b} {sent.day}, {sent:%Y at %I:%M %p}\n"
            f"Subject: {subject}\n"
            f"To: {message['To']}\n"
        )
        prefix = "Fwd: "
    message_id = original.message_id.replace("<", f"<fwd-{style}-")
    outer = EmailMessage()
    outer["From"] = f"{forwarder[0]} <{forwarder[1]}>"
    outer["To"] = INBOX
    outer["Subject"] = ("FW: " if style == "attachment" else prefix) + subject
    outer["Date"] = format_datetime(sent + timedelta(hours=1))
    outer["Message-ID"] = message_id
    if style == "attachment":
        outer.set_content(note.strip())
        outer.add_attachment(message)
    else:
        outer.set_content(note + header + "\n" + body)
        for document in original.documents:
            maintype, subtype = document.content_type.split("/", 1)
            outer.add_attachment(
                document.data, maintype=maintype, subtype=subtype, filename=document.filename
            )
    outer.set_boundary(f"=={slug(message_id)[:40]}==")
    return RenderedEmail(
        filename=original.filename.replace(".eml", f"_forwarded_{style}.eml"),
        data=outer.as_bytes(),
        message_id=message_id,
        expected=original.expected,
        submission_references=original.submission_references,
        documents=original.documents,
    )
