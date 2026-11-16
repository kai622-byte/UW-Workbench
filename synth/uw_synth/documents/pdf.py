"""A small page writer over ReportLab, so layouts know which page each value lands on."""

from __future__ import annotations

import io

from reportlab.lib.pagesizes import landscape, letter
from reportlab.pdfgen import canvas

MARGIN = 46.0
REGULAR = "Helvetica"
BOLD = "Helvetica-Bold"


class PdfWriter:
    def __init__(self, title: str, *, wide: bool = False) -> None:
        self._buffer = io.BytesIO()
        self.width, self.height = landscape(letter) if wide else letter
        # invariant=1 leaves out the creation time, so output is reproducible.
        self.canvas = canvas.Canvas(
            self._buffer, pagesize=(self.width, self.height), invariant=1, pageCompression=0
        )
        self.canvas.setTitle(title)
        self.page = 1
        self.y = self.height - MARGIN

    @property
    def right(self) -> float:
        return self.width - MARGIN

    def new_page(self) -> None:
        self.canvas.showPage()
        self.page += 1
        self.y = self.height - MARGIN

    def room(self, height: float) -> bool:
        return self.y - height >= MARGIN

    def ensure(self, height: float) -> bool:
        """Start a new page if `height` does not fit. True when it did."""
        if self.room(height):
            return False
        self.new_page()
        return True

    def put(
        self, x: float, text: str, *, size: float = 9, bold: bool = False, right: bool = False
    ) -> None:
        """Draw `text` on the current line without moving down."""
        self.canvas.setFont(BOLD if bold else REGULAR, size)
        if right:
            self.canvas.drawRightString(x, self.y, text)
        else:
            self.canvas.drawString(x, self.y, text)

    def down(self, amount: float = 13) -> None:
        self.y -= amount

    def line(self, text: str, *, x: float = MARGIN, size: float = 9, bold: bool = False) -> None:
        self.put(x, text, size=size, bold=bold)
        self.down(size + 4)

    def rule(self, *, gap: float = 6) -> None:
        self.canvas.setLineWidth(0.5)
        self.canvas.line(MARGIN, self.y + 3, self.right, self.y + 3)
        self.down(gap)

    def box(self, x: float, top: float, width: float, height: float) -> None:
        self.canvas.setLineWidth(0.5)
        self.canvas.rect(x, top - height, width, height)

    def finish(self) -> bytes:
        self.canvas.showPage()
        self.canvas.save()
        return self._buffer.getvalue()
