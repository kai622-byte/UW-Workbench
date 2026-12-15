"""The release compiler and verifier use curated synthetic material only."""

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from app.agent import package
from app.enums import Line

FIXTURES = Path(__file__).parent / "fixtures"
CATALOG = FIXTURES / "intelligence-catalog.json"
SELECTION = FIXTURES / "intelligence-selection.json"
TODAY = date(2026, 12, 15)


def dump(content: Any) -> bytes:
    return json.dumps(content).encode()


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def test_repeatable_release(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "synthetic.json"
    args = ["build", str(CATALOG), str(SELECTION), str(out)]
    assert package.main(args) == 0
    expected = capsys.readouterr().out.strip()
    first = out.read_bytes()
    assert expected == digest(first)
    assert package.main(["verify", str(out), expected]) == 0
    assert package.main(["verify", str(out), "0" * 64]) != 0
    assert package.main(args) != 0 and out.read_bytes() == first
    selection = json.loads(SELECTION.read_bytes())
    selection["references"].reverse()
    assert package.build(CATALOG.read_bytes(), dump(selection), TODAY) == first
    assert b"excluded-catalog-wording" not in first
    release = package.verify(first, expected, TODAY)
    assert {r.line for r in release.references} == set(Line)
    assert release.catalog_sha256 == digest(CATALOG.read_bytes())
    assert all(
        r.source_version == "1" and r.rights.use == "offline-reference" for r in release.references
    )
    assert release.approval.status == "simulated" and release.kind == "synthetic"


@pytest.mark.parametrize(
    "problem",
    [
        "line",
        "mapping",
        "version",
        "digest",
        "absent",
        "unrelated",
        "source",
        "duplicate-id",
        "duplicate-topic",
        "expired",
        "rights",
        "use",
        "approval",
        "future",
        "missing-locator",
        "extra",
        "edition",
        "approval-record",
    ],
)
def test_invalid_selection(problem: str) -> None:
    catalog = json.loads(CATALOG.read_bytes())
    selection = json.loads(SELECTION.read_bytes())
    note = selection["references"][0]
    edition = selection["editions"][note["source"]]
    match problem:
        case "line":
            note["line"] = "commercial_auto"
        case "mapping":
            catalog["workbench_lines"]["property"] = "A"
        case "version":
            selection["catalog_version"] = "another"
        case "absent":
            note["criterion"] = "missing"
        case "unrelated":
            catalog["criteria"][0]["sources"] = ["another"]
        case "source":
            del catalog["sources"][note["source"]]
        case "duplicate-id":
            catalog["criteria"].append(catalog["criteria"][0])
        case "duplicate-topic":
            selection["references"].append(note)
        case "expired":
            edition["rights"]["valid_through"] = "2025-01-01"
        case "rights":
            edition["rights"]["status"] = "unknown"
        case "use":
            edition["rights"]["use"] = "redistribute"
        case "approval":
            selection["approval"]["status"] = "draft"
        case "future":
            selection["approval"]["approved_on"] = "2028-01-01"
        case "missing-locator":
            del note["locator"]
        case "extra":
            note["case"] = "unapproved content"
        case "edition":
            edition["source_version"] = ""
        case "approval-record":
            selection["approval"]["record"] = "  "
    selection["catalog_sha256"] = "0" * 64 if problem == "digest" else digest(dump(catalog))
    with pytest.raises(package.PackageError):
        package.build(dump(catalog), dump(selection), TODAY)


def test_verify_against_independent_digest_and_dates() -> None:
    raw = package.build(CATALOG.read_bytes(), SELECTION.read_bytes(), TODAY)
    with pytest.raises(package.PackageError):
        package.verify(raw + b" ", digest(raw), TODAY)
    with pytest.raises(package.Stale):
        package.verify(raw, digest(raw), date(2100, 1, 1))
    bundle = json.loads(raw)
    bundle["approval"]["status"] = "revoked"
    altered = dump(bundle)
    with pytest.raises(package.Denied):
        package.verify(altered, digest(altered), TODAY)
    bundle["approval"]["status"] = "simulated"
    bundle["kind"] = "reviewed"
    altered = dump(bundle)
    with pytest.raises(package.Denied):
        package.verify(altered, digest(altered), TODAY)


@pytest.mark.parametrize("raw", [b"{", b'{"x":1,"x":2}', b"[" * 2048, b"x" * 1_048_577])
def test_invalid_bytes(raw: bytes) -> None:
    with pytest.raises(package.PackageError):
        package.verify(raw, digest(raw), TODAY)
    with pytest.raises(package.PackageError):
        package.build(raw, SELECTION.read_bytes(), TODAY)


def test_cli_errors_do_not_print_material(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "draft"
    path.write_bytes(b'{"secret":"unapproved content"}')
    output = tmp_path / "package"
    assert package.main(["build", str(CATALOG), str(path), str(output)]) != 0
    assert not output.exists()
    result = capsys.readouterr()
    assert result.err and "unapproved content" not in result.err + result.out


def test_previously_valid_schema_cannot_hide_a_duplicate_status() -> None:
    raw = package.build(CATALOG.read_bytes(), SELECTION.read_bytes(), TODAY)
    modified = raw.replace(
        b'"status": "simulated"', b'"status": "revoked", "status": "simulated"', 1
    )
    assert modified != raw
    with pytest.raises(package.PackageError, match="duplicate"):
        package.verify(modified, digest(modified), TODAY)


def test_source_digest_binds_even_unexported_catalog_fields() -> None:
    catalog = json.loads(CATALOG.read_bytes())
    catalog["criteria"][0]["title"] = "Another edition"
    with pytest.raises(package.PackageError, match="digest"):
        package.build(dump(catalog), SELECTION.read_bytes(), TODAY)


def test_source_clearance_and_carrier_approval_are_separate() -> None:
    selection = json.loads(SELECTION.read_bytes())
    selection.update(kind="reviewed", organisation_id="00000000-0000-4000-8000-000000000001")
    selection["approval"]["status"] = "approved"
    with pytest.raises(package.Denied):
        package.build(CATALOG.read_bytes(), dump(selection), TODAY)
    selection["editions"]["synthetic-review-notes"]["rights"]["status"] = "cleared"
    raw = package.build(CATALOG.read_bytes(), dump(selection), TODAY)
    verified = package.verify(raw, digest(raw), TODAY)
    assert str(verified.organisation_id) == selection["organisation_id"]
    assert verified.approval.record == "example-review"
    selection["approval"]["status"] = "draft"
    with pytest.raises(package.Denied):
        package.build(CATALOG.read_bytes(), dump(selection), TODAY)
