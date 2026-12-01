"""Rebuild each role's one-page deck in docs/manual from its slide files.

With --check, write nothing and exit 1 if any page differs from what would be built.
"""

import argparse
import html
import json
import re
import sys
from pathlib import Path

MANUAL = Path(__file__).resolve().parents[2] / "docs" / "manual"
BLOB = re.compile(r'src="/_blob/[0-9a-f]{32}"')
SECTION_ID = re.compile(r"<section\b[^>]*?\bid=\"([^\"]*)\"")


class BuildError(Exception):
    pass


def slide_text(role: str, sid: str) -> str:
    for path in (MANUAL / role / "slides" / f"{sid}.html", MANUAL / "shared" / f"{sid}.html"):
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            break
    else:
        raise BuildError(f"{role}: slide {sid!r} is in deck.json but has no file")
    ids = SECTION_ID.findall(text)
    if not ids:
        raise BuildError(f"{role}: slide {sid!r} has no <section id>")
    for found in ids:
        if found != sid:
            raise BuildError(f"{role}: slide {sid!r} holds <section id={found!r}>")
    if BLOB.search(text):
        if not (MANUAL / role / "screens" / f"{sid}.png").is_file():
            raise BuildError(
                f"{role}: slide {sid!r} has a picture but {role}/screens/{sid}.png does not exist"
            )
        text = BLOB.sub(f'src="{role}/screens/{sid}.png"', text)
    return text.strip()


def build(role: str) -> str:
    deck = json.loads((MANUAL / role / "deck.json").read_text(encoding="utf-8"))
    sections = [slide_text(role, sid) for sid in deck["order"]]
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{html.escape(deck["title"])}</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap">
<style>
h1, h2, h3, p {{ margin: 0; }}
</style>
<link rel="stylesheet" href="deck.css">
<style>
html {{ background: #1B2430; }}
body {{ margin: 0; width: 1920px; }}
section {{ position: relative; box-sizing: border-box; width: 1920px; height: 1080px; overflow: hidden; margin: 0 0 24px; }}
@page {{ size: 1920px 1080px; margin: 0; }}
@media print {{ html {{ zoom: 1 !important; }} section {{ margin: 0; break-after: page; }} }}
</style>
<script>
addEventListener("DOMContentLoaded", function fit() {{
  document.documentElement.style.zoom = Math.min(1, innerWidth / 1920);
  addEventListener("resize", fit, {{ once: true }});
}});
</script>
</head>
<body>
{chr(10).join(sections)}
</body>
</html>
"""  # noqa: E501


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="write nothing; exit 1 if stale")
    check = parser.parse_args().check
    roles = sorted(p.parent.name for p in MANUAL.glob("*/deck.json"))
    try:
        pages = {role: build(role) for role in roles}
    except BuildError as error:
        print(f"build-pages: {error}", file=sys.stderr)
        return 2
    stale = []
    for role, page in pages.items():
        path = MANUAL / f"{role}.html"
        current = path.read_text(encoding="utf-8") if path.is_file() else None
        changed = current != page
        if check:
            if changed:
                stale.append(path.name)
                print(f"{path.name}: out of date")
            continue
        if changed:
            path.write_text(page, encoding="utf-8", newline="\n")
        print(f"{path.name}: {'changed' if changed else 'unchanged'}")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
