"""Run providers over the test set and write the accuracy report."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

from app import llm
from app.config import get_settings
from app.enums import DocumentType, EmailKind
from app.extraction import fields, registry
from app.extraction.interface import ExtractionResult, ProviderUnavailable
from app.intake import reading
from uw_synth import GENERATOR_VERSION

from uw_evals.dataset import TestSet, stored
from uw_evals.scoring import DocumentScore, FieldScore, not_measured, score_document

_HASH = re.compile(r" \([0-9a-f]{12}\)")
FAILED = "The provider failed: "

KIND_LABELS = {
    "application": "Application",
    "statement_of_values": "Statement of values",
    "loss_run": "Loss run",
    "named_insured_schedule": "Schedule of named insureds",
    "vehicle_schedule": "Schedule of vehicles",
}


@dataclass
class StepScore:
    """An intake step that is not extraction: email reading, document classification."""

    name: str
    total: int = 0
    correct: int = 0
    not_measured: int = 0
    # Asked, but the model gave no usable answer (refused, cut off): counted as not correct.
    failed: int = 0
    reason: str | None = None
    failed_reasons: list[str] = field(default_factory=list)


@dataclass
class Report:
    meta: dict[str, Any]
    providers: dict[str, list[DocumentScore]] = field(default_factory=dict)
    steps: list[StepScore] = field(default_factory=list)


def run_provider(test_set: TestSet, name: str) -> list[DocumentScore]:
    scores = []
    for document in test_set.documents:
        kind = DocumentType(document.kind)
        slot = registry.SLOT_FOR_TYPE.get(kind)
        if slot is None:
            scores.append(not_measured(document, f"No extraction slot reads a {kind.value}"))
            continue
        provider = registry.provider_named(slot, name)
        try:
            result = provider(stored(document), kind)
        except ProviderUnavailable as exc:
            scores.append(not_measured(document, str(exc)))
            continue
        except Exception as exc:
            # A provider that fails on a document has read nothing from it.
            score = score_document(
                document, ExtractionResult(provider=name, version="failed", values=[])
            )
            score.reason = f"{FAILED}{type(exc).__name__}: {exc}"
            score.provider_version = None
            scores.append(score)
            continue
        scores.append(score_document(document, result))
    return scores


def run_steps(test_set: TestSet) -> list[StepScore]:
    classify = StepScore("Document classification")
    for document in test_set.documents:
        classify.total += 1
        try:
            pages = [p.text for p in stored(document).pages]
            answer = reading.classify_document(document.filename, pages)
        except llm.ModelUnavailable as exc:
            classify.not_measured += 1
            classify.reason = str(exc)
            continue
        except llm.ModelError as exc:
            classify.failed += 1
            classify.failed_reasons.append(str(exc))
            continue
        confident = answer["confidence"] >= reading.CLASSIFY_MIN_CONFIDENCE
        classify.correct += int(confident and answer["type"] == document.kind)

    emails = StepScore("Email reading: new submission, follow-up or unrelated")
    for email in test_set.emails:
        emails.total += 1
        # A reply in a known thread is placed without the model; the reading is only
        # asked about emails that need it. Here every email is read, as the harder test.
        import email as email_package
        from email import policy

        message = email_package.message_from_bytes(email.data, policy=policy.default)
        body = message.get_body(preferencelist=("plain",))
        try:
            answer_email = reading.read_email(
                sender=str(message["From"]),
                received=str(message["Date"]),
                subject=str(message["Subject"]),
                body=body.get_content() if body else "",
                attachments=[(d.filename, stored(d).pages[0].text) for d in email.documents],
                open_submissions=[],
            )
        except llm.ModelUnavailable as exc:
            emails.not_measured += 1
            emails.reason = str(exc)
            continue
        except llm.ModelError as exc:
            emails.failed += 1
            emails.failed_reasons.append(str(exc))
            continue
        expected = EmailKind(email.expected)
        if expected == EmailKind.FOLLOW_UP:
            # With no open submissions listed, a follow-up cannot be told from a new one.
            emails.total -= 1
            continue
        right_kind = answer_email.kind == expected
        right_split = len(answer_email.submissions) == len(email.submission_references)
        emails.correct += int(right_kind and right_split)
    return [classify, emails]


def build(test_set: TestSet, providers: list[str], *, steps: bool = True) -> Report:
    settings = get_settings()
    report = Report(
        meta={
            "generator_version": GENERATOR_VERSION,
            "seed": test_set.dataset.seed,
            "as_of": test_set.dataset.as_of.isoformat(),
            "submissions": len(test_set.dataset.submissions),
            "documents": len(test_set.documents),
            "model_route": settings.model_route,
            "model": settings.model_name,
            "model_effort": settings.model_effort,
            "model_mode": settings.model_mode,
            "model_status": llm.status(),
        }
    )
    for name in providers:
        report.providers[name] = run_provider(test_set, name)
    if steps:
        report.steps = run_steps(test_set)
    return report


# -- output ------------------------------------------------------------------------


def _counted(reasons: Sequence[str | None]) -> str:
    """How many, then each distinct reason with its count."""
    counts: dict[str, int] = {}
    for reason in reasons:
        text = _HASH.sub("", (reason or "").removeprefix(FAILED))
        counts[text] = counts.get(text, 0) + 1
    return f"{len(reasons)}. " + "; ".join(f"{text} ({n})" for text, n in counts.items())


def _percent(score: FieldScore) -> str:
    return "n/a" if score.accuracy is None else f"{score.accuracy:.1%}"


def _sum(scores: list[DocumentScore]) -> FieldScore:
    total = FieldScore()
    for score in scores:
        total.add(score.total())
    return total


def _field_order(kind: str) -> list[str]:
    order = []
    for group in fields.DOCUMENT_GROUPS[DocumentType(kind)]:
        for spec in group.fields:
            order.append(f"{group.prefix}{'[]' if group.repeated else ''}.{spec.name}")
    return order


def to_markdown(report: Report) -> str:
    meta = report.meta
    out = [
        # One route per report (docs/lanes/bg-foundry-route.md D10): never a mixed figure.
        f"# Extraction accuracy report: route `{meta.get('model_route', 'unknown')}`, model "
        f"`{meta['model']}`, effort `{meta.get('model_effort', 'unknown')}`, "
        f"mode `{meta['model_mode']}`",
        "",
        f"Test set: {meta['documents']} synthetic documents from {meta['submissions']} "
        f"submissions (generator {meta['generator_version']}, seed {meta['seed']}, "
        f"as of {meta['as_of']}). Layouts in rotation.",
        f"Model: `{meta['model']}`, mode `{meta['model_mode']}` ({meta['model_status']}).",
        "",
        "A value is correct when it means the same as the labelled value. Accuracy is "
        "correct values over labelled values, so a missed value counts against it. "
        "These are synthetic documents: cleaner than real ones, so treat the numbers "
        "as an upper bound.",
        "",
        "## Summary",
        "",
        "| Provider | Document | Measured | Labelled | Correct | Wrong | Missing | Extra | "
        "Accuracy | Evidence verified |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    unmeasured: list[str] = []
    for name, scores in report.providers.items():
        for kind, label in KIND_LABELS.items():
            of_kind = [s for s in scores if s.kind == kind]
            measured = [s for s in of_kind if s.measured]
            total = _sum(measured)
            returned = sum(sum(s.evidence.values()) for s in measured)
            verified = sum(s.evidence.get("verified", 0) for s in measured)
            evidence = f"{verified / returned:.1%}" if returned else "n/a"
            if not measured:
                out.append(f"| {name} | {label} | 0 of {len(of_kind)} | | | | | | not measured | |")
            else:
                out.append(
                    f"| {name} | {label} | {len(measured)} of {len(of_kind)} | {total.labelled} "
                    f"| {total.correct} | {total.wrong} | {total.missing} | {total.extra} "
                    f"| {_percent(total)} | {evidence} |"
                )
            reasons = sorted(
                {_HASH.sub("", s.reason) for s in of_kind if not s.measured and s.reason}
            )
            if reasons:
                skipped = len(of_kind) - len(measured)
                unmeasured.append(
                    f"- {name}, {label.lower()}: {skipped} document(s). {'; '.join(reasons)}"
                )
    if unmeasured:
        out += [
            "",
            "## Not measured",
            "",
            "A document is not measured when the provider could not run on it. In replay "
            "mode that means no recorded model response exists for it yet on this route: "
            "run `make eval-record` with the route's key set to record them.",
            "",
            *unmeasured,
        ]

    # What the model was asked but gave no usable answer to (refused, cut off, failed):
    # counted against accuracy, and listed here per task with its reasons.
    failures: list[str] = []
    for name, scores in report.providers.items():
        for kind, label in KIND_LABELS.items():
            failed = [
                s.reason
                for s in scores
                if s.kind == kind and s.measured and (s.reason or "").startswith(FAILED)
            ]
            if failed:
                failures.append(f"- {name}, {label.lower()}: {_counted(failed)}")
    for step in report.steps:
        if step.failed_reasons:
            failures.append(f"- {step.name}: {_counted(step.failed_reasons)}")
    if failures:
        out += [
            "",
            "## No usable answer",
            "",
            "Asked, but the model's answer could not be used: counted as not correct.",
            "",
            *failures,
        ]

    if report.steps:
        out += [
            "",
            "## Intake steps",
            "",
            "| Step | Measured | Correct | Accuracy |",
            "|---|---|---|---|",
        ]
        for step in report.steps:
            done = step.total - step.not_measured
            accuracy = f"{step.correct / done:.1%}" if done else "not measured"
            out.append(
                f"| {step.name} | {done} of {step.total} | "
                f"{step.correct if done else ''} | {accuracy} |"
            )

    for name, scores in report.providers.items():
        measured = [s for s in scores if s.measured]
        if not measured:
            continue
        out += ["", f"## Per field: {name}"]
        versions = sorted({s.provider_version for s in measured if s.provider_version})
        if versions:
            out += ["", f"Provider version: {', '.join(f'`{v}`' for v in versions)}"]
        for kind, label in KIND_LABELS.items():
            of_kind = [s for s in measured if s.kind == kind]
            if not of_kind:
                continue
            by_field: dict[str, FieldScore] = {}
            for score in of_kind:
                for path, entry in score.fields.items():
                    by_field.setdefault(path, FieldScore()).add(entry)
            out += [
                "",
                f"### {label} ({len(of_kind)} documents)",
                "",
                "| Field | Labelled | Correct | Wrong | Missing | Extra | Accuracy |",
                "|---|---|---|---|---|---|---|",
            ]
            for path in _field_order(kind):
                if path in by_field:
                    e = by_field[path]
                    out.append(
                        f"| `{path}` | {e.labelled} | {e.correct} | {e.wrong} | {e.missing} "
                        f"| {e.extra} | {_percent(e)} |"
                    )
            layouts = sorted({s.layout for s in of_kind})
            if len(layouts) > 1:
                out += [
                    "",
                    "| Layout | Documents | Labelled | Correct | Accuracy |",
                    "|---|---|---|---|---|",
                ]
                for layout in layouts:
                    in_layout = [s for s in of_kind if s.layout == layout]
                    total = _sum(in_layout)
                    out.append(
                        f"| {layout} | {len(in_layout)} | {total.labelled} | {total.correct} "
                        f"| {_percent(total)} |"
                    )
        mistakes = [m for s in measured for m in s.mistakes]
        if mistakes:
            out += ["", f"First mistakes ({min(len(mistakes), 15)} of {len(mistakes)}):", ""]
            for m in mistakes[:15]:
                out.append(
                    f"- `{m.document}` `{m.field}`: expected "
                    f"`{fields.to_json(m.expected)}`, got `{fields.to_json(m.got)}`"
                )
    return "\n".join(out) + "\n"


def to_json(report: Report) -> str:
    def plain(value: Any) -> Any:
        return fields.to_json(value) if not isinstance(value, dict | list) else value

    data = {
        "meta": report.meta,
        "steps": [asdict(step) for step in report.steps],
        "providers": {
            name: [
                {
                    **{k: v for k, v in asdict(score).items() if k != "mistakes"},
                    "mistakes": [
                        {
                            "field": m.field,
                            "expected": plain(m.expected),
                            "got": plain(m.got),
                        }
                        for m in score.mistakes
                    ],
                }
                for score in scores
            ]
            for name, scores in report.providers.items()
        },
    }
    return json.dumps(data, indent=2, default=str) + "\n"
