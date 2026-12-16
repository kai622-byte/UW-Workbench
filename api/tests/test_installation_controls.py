"""Boundary cases for stored evidence and restricted installations."""

import io
import json
import time
from pathlib import Path

import pytest
from app.assurance import canonical, inventory, verify
from app.installation.base import Refused
from app.intake.text import extract_pages
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from openpyxl import Workbook


def test_full_sheet_including_hidden_and_wide_cells() -> None:
    book = Workbook()
    sheet = book.active
    assert sheet
    sheet["A1"] = "first"
    sheet["A2000"] = "boundary"
    sheet["AA2001"] = "last"
    sheet.row_dimensions[2001].hidden = True
    sheet.column_dimensions["AA"].hidden = True
    data = io.BytesIO()
    book.save(data)
    pages = extract_pages("file.xlsx", "application/octet-stream", data.getvalue())
    assert len(pages) == 1
    assert all(word in pages[0] for word in ("first", "boundary", "last"))


def test_release_requires_two_distinct_signatures_and_exact_files(tmp_path: Path) -> None:
    keys = {owner: Ed25519PrivateKey.generate() for owner in ("operations", "security")}
    trust = json.dumps(
        {owner: key.public_key().public_bytes_raw().hex() for owner, key in keys.items()}
    )
    job = tmp_path / "brief.py"
    job.write_text("approved")
    approved = inventory(tmp_path)

    def receipt(owners: list[str], expires: int) -> str:
        proof: dict[str, object] = {
            "purpose": "uw-workbench-v1",
            "scope": approved,
            "expires": expires,
            "owners": owners,
        }
        proof["signatures"] = {owner: keys[owner].sign(canonical(proof)).hex() for owner in owners}
        return json.dumps(proof)

    future = int(time.time()) + 90
    good = receipt(list(keys), future)
    assert verify(approved, trust=trust, approval=good)
    for bad in ("", receipt(list(keys), 1), receipt(["operations"] * 2, future)):
        with pytest.raises(Refused):
            verify(approved, trust=trust, approval=bad)
    cache = tmp_path / "__pycache__"
    cache.mkdir()
    for path in (
        tmp_path / "requirements.txt",
        job,
        tmp_path / "unplanned.whl",
        cache / "brief.pyc",
    ):
        path.write_text("different")
        with pytest.raises(Refused):
            verify(inventory(tmp_path), trust=trust, approval=good)
        path.unlink()
        job.write_text("approved")


def test_approval_signal_contains_only_the_receipt(capsys: pytest.CaptureFixture[str]) -> None:
    from app.assurance import log_approval

    log_approval({"origin": "private.example", "role": "sensitive", "subject": "synthetic-person"})
    captured = capsys.readouterr()
    event = json.loads(captured.err)
    assert not captured.out and set(event) == {"event", "receipt"}
    assert event["event"] == "approval_verified"
    assert len(bytes.fromhex(event["receipt"])) == 32


def test_isolated_readers_are_bounded_and_recover(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.intake import isolation
    from app.intake.emails import NotAnEmail

    monkeypatch.setenv("DATABRICKS_CLIENT_SECRET", "synthetic-only")
    raw = b"From: broker@carrier.example\nSubject: Fiction\n\nLines"
    assert not isolation.cleared(raw, "unknown", "")
    assert isolation.email(raw).subject == "Fiction"
    assert isolation.pages(b"text", "file.pdf", "application/pdf") == []
    assert isolation.pages(b"odd", "file.xlsx", "application/octet-stream") == []
    with pytest.raises(NotAnEmail):
        isolation.limits(129, 1)
    with pytest.raises(NotAnEmail):
        isolation.limits(1, isolation.MAX_EXPANDED + 1)
    with monkeypatch.context() as patch:
        patch.setattr(isolation, "TIMEOUT", 0.001)
        with pytest.raises(NotAnEmail):
            isolation.email(raw)
    assert isolation.pages(b"text", "file.txt", "text/plain") == ["text"]
    book = Workbook()
    assert book.active
    book.active["AA2001"] = "late"
    data = io.BytesIO()
    book.save(data)
    assert isolation.workbook(data.getvalue()).active["AA2001"].value == "late"
    assert "late" in isolation.pages(data.getvalue(), "file.xlsx", "application/octet-stream")[0]
    book.active["A3"] = "=1+1"
    data = io.BytesIO()
    book.save(data)
    [page] = isolation.pages(data.getvalue(), "file.xlsx", "application/octet-stream")
    assert "late" in page
    [sheet] = isolation._invoke(
        "coverage", data.getvalue(), "file.xlsx", "application/octet-stream"
    )
    assert sheet["status"] == "partial" and sheet["cells"] == ["A3"] and sheet["missing"] == 1
