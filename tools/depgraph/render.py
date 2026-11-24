"""Render a report as one self-contained HTML page: no network, no build step."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

_VIEWER = Path(__file__).with_name("viewer.html")


def render_html(report: dict[str, Any]) -> str:
    # "</" is escaped so no value can close the surrounding <script> element.
    data = json.dumps(report, separators=(",", ":")).replace("</", "<\\/")
    return _VIEWER.read_text(encoding="utf-8").replace("__DATA__", data)
