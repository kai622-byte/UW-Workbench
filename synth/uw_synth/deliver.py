"""The generator's submissions in the published shape of a delivery, and a command that
posts them to the workbench as an outside ingestion product would (plan section 9a).

    make deliver KEY=wbk_...                 # this workspace's API
    make deliver KEY=wbk_... URL=https://...  # a review link (through its gate)

Each batch is one submission in each of the five lines, taken from the generated book
past the seeded submissions and the sample inbox, so none of them is already in the
workbench. A delivery carries the documents a broker would send (the application, a
statement of values with property, the loss run) and, for each value read from them,
the document, the page or cell and the quote. Values no document carries (commercial
auto's and workers compensation's governing state and limit, the vehicles) come
without evidence, as an outside product's would. One value in the general liability
delivery quotes text that is not on its page, so the check that finds it can be seen.

Everything is synthetic. Deterministic for a seed, as-of date and batch: no clock and no
global random state (the command alone reads today's date, when none is given).
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import UTC, date, datetime, time
from typing import Any

from openpyxl import load_workbook

from uw_synth.documents import RenderedDocument, render_documents
from uw_synth.generator import GENERATOR_VERSION, generate
from uw_synth.models import LINE_ORDER, Dataset, Line, Submission

PRODUCT = "Synthetic delivery generator"
KEY_HEADER = "X-Workbench-Sender-Key"
ROUTE = "/api/ingestion/deliveries"

# Past the seeded book (50) and the sample inbox's window (40), with room to spare.
FIRST = 100
# The rarest line first, so each batch finds one of each.
_PICK_ORDER: tuple[Line, ...] = (
    "workers_compensation",
    "commercial_auto",
    "excess",
    "property",
    "general_liability",
)
# Where the planted check failure goes: a quote that is not on its page.
_PLANTED_LINE: Line = "general_liability"
_PLANTED_FIELD = "insured.annual_revenue"
_PLANTED_QUOTE = "$1,234,567,890"


def dataset_for(seed: int, as_of: date, batch: int) -> Dataset:
    """Enough of the generated book to hold `batch` + 1 batches."""
    return generate(seed=seed, as_of=as_of, count=FIRST + 60 * (batch + 1))


def pick(dataset: Dataset, batch: int) -> dict[Line, Submission]:
    """One submission in each line for `batch`; earlier batches' submissions are skipped."""
    pool = dataset.submissions[FIRST:]
    used: set[str] = set()
    chosen: dict[Line, Submission] = {}
    for _ in range(batch + 1):
        chosen = {}
        for line in _PICK_ORDER:
            found = next((s for s in pool if line in s.lines and str(s.id) not in used), None)
            if found is None:
                raise ValueError(f"the generated book has no more submissions in {line}")
            chosen[line] = found
            used.add(str(found.id))
    return {line: chosen[line] for line in LINE_ORDER}


def _evidence(
    document: RenderedDocument, page: int | None, cell: str | None, quote: str
) -> dict[str, Any]:
    evidence: dict[str, Any] = {"document": document.filename, "quote": quote}
    if cell is not None:
        evidence["cell"] = cell
    else:
        evidence["page"] = page
    return evidence


def _cell_text(value: Any) -> str:
    """A cell's content as a product reading the cell (not its display format) quotes it:
    whole numbers without ".0", dates in ISO form."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == time(0) else value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else repr(value)
    return str(value).strip()


def _quotes(document: RenderedDocument) -> dict[str, str]:
    """For a workbook, what each labelled cell holds."""
    if not document.filename.lower().endswith((".xlsx", ".xlsm")):
        return {}
    workbook = load_workbook(io.BytesIO(document.data), data_only=True)
    quotes = {}
    for label in document.labels:
        if label.cell:
            sheet, _, ref = label.cell.rpartition("!")
            quotes[label.cell] = _cell_text(workbook[sheet][ref].value)
    return quotes


def _unevidenced(submission: Submission) -> list[dict[str, Any]]:
    """What no document carries: the triage fields of the lines without a reader."""
    values: list[dict[str, Any]] = []
    coverage = submission.requested_coverage
    if coverage.commercial_auto is not None:
        values += [
            {
                "path": "coverage.commercial_auto.governing_state",
                "value": coverage.commercial_auto.governing_state,
            },
            {
                "path": "coverage.commercial_auto.liability_limit",
                "value": str(coverage.commercial_auto.liability_limit),
            },
        ]
    if coverage.workers_compensation is not None:
        wc = coverage.workers_compensation
        values += [
            {"path": "coverage.workers_compensation.governing_state", "value": wc.governing_state},
            {
                "path": "coverage.workers_compensation.employers_liability_limit",
                "value": str(wc.employers_liability_limit),
            },
        ]
    for index, group in enumerate(submission.vehicle_groups):
        values += [
            {"path": f"vehicles[{index}].vehicle_type", "value": group.vehicle_type},
            {"path": f"vehicles[{index}].radius", "value": group.radius},
            {"path": f"vehicles[{index}].count", "value": group.count},
        ]
        if group.truck_size is not None:
            values.append({"path": f"vehicles[{index}].truck_size", "value": group.truck_size})
        # Generator 0.6.0: unit and use (trucks, tractors and trailers), garaging, value.
        for name in ("unit", "business_use", "garaging_state", "total_value"):
            value = getattr(group, name)
            if value is not None:
                values.append({"path": f"vehicles[{index}].{name}", "value": str(value)})
    return values


def delivery(dataset: Dataset, submission: Submission, *, planted: bool = False) -> dict[str, Any]:
    """One submission in the published shape (`DeliveryIn`, docs/contracts/delivery.md)."""
    broker = next(b for b in dataset.brokers if b.id == submission.broker_id)
    producer = next(p for p in broker.producers if p.id == submission.producer_id)
    documents = render_documents(dataset, submission)
    values: list[dict[str, Any]] = []
    for document in documents:
        cells = _quotes(document)
        for label in document.labels:
            quote = cells.get(label.cell, label.text) if label.cell else label.text
            if planted and label.field == _PLANTED_FIELD:
                quote = _PLANTED_QUOTE
            values.append(
                {
                    "path": label.field,
                    "value": label.value,
                    "evidence": _evidence(document, label.page, label.cell, quote),
                }
            )
    values += _unevidenced(submission)
    return {
        "external_id": f"synthetic-{dataset.seed}-{dataset.as_of:%Y%m%d}-{submission.reference}",
        "product": PRODUCT,
        "product_version": GENERATOR_VERSION,
        "broker": {"name": producer.name, "email": producer.email},
        "documents": [
            {
                "name": document.filename,
                "content_type": document.content_type,
                "content_base64": base64.b64encode(document.data).decode("ascii"),
            }
            for document in documents
        ],
        "values": values,
    }


def deliveries(seed: int, as_of: date, batch: int = 0) -> list[tuple[Line, dict[str, Any]]]:
    """A batch: one delivery in each of the five lines, in the lines' order."""
    dataset = dataset_for(seed, as_of, batch)
    return [
        (line, delivery(dataset, submission, planted=line == _PLANTED_LINE))
        for line, submission in pick(dataset, batch).items()
    ]


# -- the command -------------------------------------------------------------------------


def _gate_token(url: str) -> str | None:
    """A token for Azure's sign-in layer in front of a review link, from the Azure CLI."""
    if os.environ.get("GATE_TOKEN"):
        return os.environ["GATE_TOKEN"]
    if url.startswith(("http://localhost", "http://127.0.0.1")):
        return None
    client = os.environ.get("GATE_CLIENT_ID")
    try:
        if not client:
            client = subprocess.run(
                ["gh", "variable", "get", "GATE_CLIENT_ID"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
        return subprocess.run(
            [
                "az",
                "account",
                "get-access-token",
                "--resource",
                f"api://{client}",
                "--query",
                "accessToken",
                "-o",
                "tsv",
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        detail = getattr(exc, "stderr", "") or str(exc)
        print(
            "Could not get a token for the review link's sign-in layer. Sign in once with\n"
            f"  az login --scope api://{client or '<GATE_CLIENT_ID>'}/.default\n"
            f"then run this again, or set GATE_TOKEN. ({detail.strip()})",
            file=sys.stderr,
        )
        raise SystemExit(2) from exc


def post(url: str, key: str, body: dict[str, Any], token: str | None) -> tuple[int, dict[str, Any]]:
    headers = {"Content-Type": "application/json", KEY_HEADER: key}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(
        url.rstrip("/") + ROUTE, data=json.dumps(body).encode(), headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        text = exc.read().decode(errors="replace")
        try:
            return exc.code, json.loads(text)
        except ValueError:
            return exc.code, {"detail": text[:300]}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Post synthetic deliveries, one in each line, to the workbench."
    )
    parser.add_argument("--key", required=True, help="the sender's key, wbk_...")
    parser.add_argument("--url", default="http://localhost:8000", help="the workbench's address")
    parser.add_argument("--batch", type=int, default=1, help="0 is the seed's; 1 and on are fresh")
    parser.add_argument("--seed", type=int, default=20261114)
    parser.add_argument("--as-of", type=date.fromisoformat, default=None, help="YYYY-MM-DD")
    args = parser.parse_args()
    if not args.key.strip():
        parser.error("give the sender's key: make deliver KEY=wbk_...")

    as_of = args.as_of or datetime.now(UTC).date()
    token = _gate_token(args.url)
    failed = 0
    for line, body in deliveries(args.seed, as_of, args.batch):
        status, answer = post(args.url, args.key.strip(), body, token)
        if status in (200, 201):
            outcome = {200: "already delivered, first result", 201: "delivered"}[status]
            findings = len(answer.get("findings", []))
            print(
                f"{line:22} {body['external_id']}: {outcome}; {answer.get('status')}, "
                f"{answer.get('value_count')} values, {findings} finding(s)"
            )
        else:
            failed += 1
            print(f"{line:22} {body['external_id']}: refused ({status}) {answer.get('detail')}")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
