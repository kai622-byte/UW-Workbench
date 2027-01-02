"""Writes fixtures/pdf-limits.json: where exactly pypdf 7.1.0 gave a gap its space or its line.

Run it with that version, in the repository's root folder, after a change to the rows or to
their fonts (a pypdf of its own for this one run; nothing is installed):

    uv run --with pypdf==7.1.0 python api/tests/pdf_limits.py

Each row shows some text, moves by a number N and shows a "5". 7.1.0 itself reads the row with
one number after another, halving the distance, until two neighbouring floating point numbers
are left: it joins the texts at the lower one and parts them at the upper one, which is kept.
"""

import json
import random

import pypdf
from test_pdf_text import LIMITS, ROW_FONTS, parted

SIZES = ["5", "7.98", "8", "9", "9.38", "9.96", "10", "11", "11.04", "12", "18", "18.7", "21"]
SPACINGS = ["0", "0", "0.1", "0.25", "1", "2", "-0.2"]
# From 0 0 the number found is the sum of the limit and the width itself. Further along, the
# position takes the last digits of that sum, so a fault in them would not show.
STARTS = ["0 0", "0 0", "0 0", "50 700"]
# Turned and scaled pages whose sums give the same last digit on every computer.
TURNS = [
    *["1 0 0 1 0 0"] * 4,
    "1 0 0 1 12.5 7.25",
    "2 0 0 2 0 0",
    ".5 0 0 -.5 0 800",
    "0 1 -1 0 800 0",
]
MOVES = {  # N is the number that is looked for, Y the height of the row
    "a space": [
        "N 0 Td",
        "N 0 TD",
        "1 0 0 1 N Y Tm",
        "ET BT N Y Td",
        "ET Q q BT 1 0 0 1 N Y Tm",
        "[(1) -900 (2)] TJ N 0 Td",
    ],
    "a space after another font": ["N 0 Td", "1 0 0 1 N Y Tm"],
    "a space in a TJ": ["[(12) -N (5)] TJ", "[-N (5)] TJ"],
    "a new line": ["3 -N Td", "3 N TD", "N TL T*", "N TL () '"],
}


def row(rnd: random.Random, kind: str) -> str:
    def font(name: str = "") -> str:
        return f"/{name or rnd.choice(list(ROW_FONTS))} {rnd.choice(SIZES)} Tf"

    def text(most: int = 6) -> str:
        said = "".join(rnd.choice("0123456789,.") for _ in range(rnd.randint(1, most)))
        pair = f"[({said}) {rnd.randint(-90, 90)} (7)] TJ"
        return rnd.choice([f"({said}) Tj", f"({said}) Tj", pair if most > 1 else f"({said}) Tj"])

    steps = [
        f"q {rnd.choice(TURNS)} cm {rnd.choice(SPACINGS)} Tc",
        rnd.choice(["", "5 Tw", "150 Tz"]),
    ]
    start = rnd.choice(STARTS)
    # Beside a wide text the last digits of the limit are rounded away. F9 has hardly a width.
    first = font("F9" if kind == "a space after another font" else "")
    steps.append(f"BT {first} {rnd.choice([f'{start} Td', f'1 0 0 1 {start} Tm'])}")
    if kind == "a space after another font":
        steps += [text(1), font(), *[font()] * rnd.randint(0, 1)]
    else:
        steps.append(text())
        for _ in range(rnd.choice([0, 0, 1, 2])):
            steps += [rnd.choice([font(), f"{rnd.choice(SPACINGS)} Tc", ""]), text()]
        steps += [font() for _ in range(rnd.choice([0, 0, 1, 1, 2]))]
    steps.append(rnd.choice(MOVES[kind]).replace("Y", start.split()[1]))
    steps.append("ET Q" if kind == "a space in a TJ" else "(5) Tj ET Q")
    return " ".join(step for step in steps if step)


def limit(row: str, kind: str) -> float | None:
    low, high = 0.0, 1000.0
    if parted(read, row, low, kind) or not parted(read, row, high, kind):
        return None
    while low < (middle := (low + high) / 2) < high:
        if parted(read, row, middle, kind):
            high = middle
        else:
            low = middle
    return high


def read(page: pypdf.PageObject) -> str:
    return page.extract_text()


if __name__ == "__main__":
    assert pypdf.__version__ == "7.1.0", "run it as its first lines say"
    rnd = random.Random(165)
    found: dict[str, dict[str, float]] = {}
    for kind in MOVES:
        limits = found[kind] = {}
        while len(limits) < 100:
            tried = row(rnd, kind)
            if (number := limit(tried, kind)) is not None:
                limits[tried] = number
    LIMITS.write_text(json.dumps(found, indent=1) + "\n")
