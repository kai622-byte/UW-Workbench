"""Only bounded bytes enter the parser. Only data is returned to the service."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
from dataclasses import asdict
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.intake.emails import Attachment, NotAnEmail, ParsedEmail

MAX_BYTES = 40 * 1024 * 1024
MAX_EXPANDED = 80 * 1024 * 1024
MAX_ATTACHMENTS = 128
MAX_PAGES = 500
MAX_TEXT = 8_000_000
TIMEOUT = 25
_slots = threading.BoundedSemaphore(2)


def cleared(raw: bytes, organisation: str, receipt: str) -> bool:
    from app.assurance import verify
    from app.installation.base import Refused

    try:
        verify(
            {
                "operation": "clear-email",
                "organisation": organisation,
                "sha256": hashlib.sha256(raw).hexdigest(),
            },
            trust=os.environ.get("WORKBENCH_TRUST", ""),
            approval=receipt,
        )
        return True
    except Refused:
        return False


def limits(count: int, size: int) -> None:
    if count > MAX_ATTACHMENTS or size > MAX_EXPANDED:
        raise NotAnEmail("The attachments exceed the combined reading limit")


def _invoke(kind: str, raw: bytes, name: str = "", media: str = "") -> Any:
    if len(raw) > MAX_BYTES or not _slots.acquire(timeout=2):
        raise NotAnEmail("The file is too large or all readers are busy")
    try:
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryFile() as output:
            child = subprocess.run(
                [sys.executable, "-I", "-B", str(Path(__file__).resolve()), kind],
                cwd=folder,
                env={"SYSTEMROOT": os.environ["SYSTEMROOT"]} if os.name == "nt" else {},
                input=json.dumps([name, media]).encode() + b"\n" + raw,
                stdout=output,
                stderr=subprocess.DEVNULL,
                timeout=TIMEOUT,
                close_fds=True,
            )
            if child.returncode or output.tell() > MAX_EXPANDED:
                raise ValueError
            output.seek(0)
            return json.load(output)
    except (subprocess.SubprocessError, OSError, ValueError):
        raise NotAnEmail("The file could not be read within the permitted limits") from None
    finally:
        _slots.release()


def email(raw: bytes, name: str = "") -> ParsedEmail:
    values = _invoke("email", raw, name)
    values["received_at"] = datetime.fromisoformat(values["received_at"])
    for item in values["attachments"]:
        item["data"] = base64.b64decode(item["data"], validate=True)
    values["attachments"] = [Attachment(**item) for item in values["attachments"]]
    return ParsedEmail(**values)


def pages(raw: bytes, name: str, media: str) -> list[str]:
    try:
        result = _invoke("pages", raw, name, media)
        if isinstance(result, list) and all(isinstance(page, str) for page in result):
            return result
    except NotAnEmail:
        pass
    return []


def workbook(raw: bytes) -> Any:
    from openpyxl import Workbook

    book = Workbook()
    book.remove(book.worksheets[0])
    for title, cells in _invoke("book", raw):
        sheet = book.create_sheet(title)
        for row, column, value, kind in cells:
            if kind == "date":
                value = date.fromisoformat(value)
            elif kind == "datetime":
                value = datetime.fromisoformat(value)
            elif kind == "time":
                value = time.fromisoformat(value)
            elif kind == "timedelta":
                value = timedelta(seconds=value)
            cell = sheet.cell(row, column, value)
            if isinstance(value, str):
                cell.data_type = "s"
    return book


def _process(kind: str, raw: bytes, name: str, media: str) -> Any:
    if kind == "email":
        from app.intake.emails import parse_eml
        from app.intake.msg import is_compound_file, parse_msg

        item = parse_msg(raw, name) if name and is_compound_file(raw) else parse_eml(raw)
        limits(len(item.attachments), sum(len(a.data) for a in item.attachments))
        if len(item.body) > MAX_TEXT:
            raise ValueError
        result = asdict(item)
        result["received_at"] = item.received_at.isoformat()
        for attachment in result["attachments"]:
            attachment["data"] = base64.b64encode(attachment["data"]).decode()
        return result
    if kind == "coverage":
        from app.intake.coverage import inspect_source

        return inspect_source(name, media, raw)
    if kind == "pages":
        from app.intake.text import _extract, is_pdf, is_spreadsheet

        if (is_pdf(name, media, raw) or name.lower().endswith(".pdf")) and not raw.startswith(
            b"%PDF-"
        ):
            raise ValueError
        if is_spreadsheet(name) and not raw.startswith(b"PK"):
            raise ValueError
        text = _extract(name, media, raw)
        if len(text) > MAX_PAGES or sum(map(len, text)) > MAX_TEXT:
            raise ValueError
        return text
    if kind == "book":
        from app.extraction.sheets import _load

        book = _load(raw)
        return [
            [
                sheet.title,
                [
                    [cell.row, cell.column, cell.value, type(cell.value).__name__]
                    for cell in sheet._cells.values()
                    if cell.value is not None
                ],
            ]
            for sheet in book.worksheets
        ]
    raise ValueError


def _encode(value: object) -> object:
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, timedelta):
        return value.total_seconds()
    raise ValueError


def _guard(event: str, args: tuple[Any, ...]) -> None:
    if event.startswith(("socket.", "subprocess.", "os.system", "os.exec", "os.fork", "os.spawn")):
        raise PermissionError


def _reader() -> None:
    if os.name == "posix":
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (15, 15))
        resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_EXPANDED, MAX_EXPANDED))
        if sys.platform == "linux":
            resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    sys.addaudithook(_guard)
    name, media = json.loads(sys.stdin.buffer.readline(8192))
    data = sys.stdin.buffer.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError
    json.dump(
        _process(sys.argv[1], data, name, media), sys.stdout, default=_encode, allow_nan=False
    )


if __name__ == "__main__":
    _reader()
