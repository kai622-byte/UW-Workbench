"""The owner's invented inputs and what is derived from them (contract section 8).

- `appetite-guide.xlsx`: the owner's appetite guide, as written (without its empty
  hidden sheet): the SIC mapping and the grid of sub-industry by line.
- `endorsement-recommendations.xlsx`: the owner's endorsements by sub-industry and line,
  known by number. Their titles are proprietary and are never added here.
- `appetite-rules.xlsx`, `endorsement-rules.xlsx`: derived from the two by `derive.py`,
  never edited by hand. The appetite rules are the answer key the model's drafting is
  measured against.
- `appetite-guide.pdf`: the guide rendered from the workbook, so drafting can be tried on
  a PDF as well.
- `profitability-table.csv`: generated, labelled synthetic: a tier and a note per line,
  state and industry type. Never a premium.
- `playbook.xlsx`: the owner's invented underwriting playbook, edited by hand: a grid of
  sub-industry by line whose cells are free-text passages (rules of thumb, things to look
  for in the documents, notes). Uploaded, it splits into one passage per filled cell.
- `playbook-flags.xlsx`: what each playbook passage should become (a rule that flags or
  comments, a "look for", or a note), written by `derive.py` from the playbook and its
  answer key `playbook_key.py`, which the owner confirms; never edited by hand.
- `likelihood-model.json`: a placeholder likelihood model in the workbench's file format,
  labelled synthetic, with coefficients set by hand (the synthetic history holds no signal
  to fit); the model to use is fitted at work (depth contract DP15).
- `underwriting-guideline.xlsx`: an invented underwriting guideline, a row per passage, and
  its answer key `guideline_key.py`, which the owner confirms. Nothing is derived from it yet.
- `letter-of-authority.xlsx`: invented letters of authority: a row per person, line and kind.
"""

from __future__ import annotations

import re
from pathlib import Path

HERE = Path(__file__).parent
APPETITE_GUIDE = HERE / "appetite-guide.xlsx"
ENDORSEMENTS = HERE / "endorsement-recommendations.xlsx"
APPETITE_RULES = HERE / "appetite-rules.xlsx"
ENDORSEMENT_RULES = HERE / "endorsement-rules.xlsx"
APPETITE_GUIDE_PDF = HERE / "appetite-guide.pdf"
PROFITABILITY_TABLE = HERE / "profitability-table.csv"
PLAYBOOK = HERE / "playbook.xlsx"
PLAYBOOK_FLAGS = HERE / "playbook-flags.xlsx"
LIKELIHOOD_MODEL = HERE / "likelihood-model.json"
UNDERWRITING_GUIDELINE = HERE / "underwriting-guideline.xlsx"
LETTER_OF_AUTHORITY = HERE / "letter-of-authority.xlsx"


def industry_key(name: str) -> str:
    """The key an industry type is known by: its name, lower case, words joined by _."""
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
