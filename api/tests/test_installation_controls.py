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
    for path in (tmp_path / "requirements.txt", job, tmp_path / "unplanned.whl"):
        path.write_text("different")
        with pytest.raises(Refused):
            verify(inventory(tmp_path), trust=trust, approval=good)
        path.unlink()
        job.write_text("approved")
