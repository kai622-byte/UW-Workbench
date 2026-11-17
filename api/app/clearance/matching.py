"""Is one insured the same as another? Compared by tax ID, name and address.

Plain code with its reasons: every comparison returns what matched and how closely,
which is stored as the finding's `basis` and worded for a person by `wording`.

- **Exact**: the same tax ID and the same name (once punctuation, case and words such
  as "Inc." or "LLC" are set aside). The system records it as the same insured.
- **Near**, for a person to decide:
  - the same tax ID with another name (a rename, or a mistyped tax ID);
  - the same name, or the same address with names at least 60% alike, whatever the
    tax IDs say;
  - names at least 85% alike when a tax ID is unknown on either side.
- Anything else is no match. Two known, different tax IDs at different addresses are
  different insureds however alike their names: invented names share many words.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any, Literal

from app.models import Insured

# With a tax ID unknown, names at least this alike are worth asking a person about.
NEAR_NAME = 0.85
# At the same address, a looser likeness is enough to ask.
NEAR_NAME_SAME_ADDRESS = 0.6

# Words that say what kind of company it is, not which company.
_ENTITY_WORDS = {
    "inc", "incorporated", "llc", "llp", "lp", "pllc", "pc", "co", "corp", "corporation",
    "company", "ltd", "limited", "the", "group", "holdings",
}  # fmt: skip
_STREET_WORDS = {
    "street": "st", "avenue": "ave", "road": "rd", "boulevard": "blvd", "drive": "dr",
    "lane": "ln", "court": "ct", "place": "pl", "parkway": "pkwy", "highway": "hwy",
    "suite": "ste", "north": "n", "south": "s", "east": "e", "west": "w",
}  # fmt: skip

Verdict = Literal["same", "different", "missing"]


def name_key(name: str | None) -> str:
    """A name with case, punctuation and entity words set aside: "Ironvale HVAC, Inc."
    and "IRONVALE HVAC INC" both give "ironvale hvac"."""
    if not name:
        return ""
    # Full stops go first, so "L.L.C." reads as "llc"; other punctuation splits words.
    plain = name.lower().replace(".", "").replace("&", " and ")
    words = re.sub(r"[^a-z0-9 ]", " ", plain).split()
    kept = [w for w in words if w not in _ENTITY_WORDS]
    return " ".join(kept or words)


def name_similarity(a: str | None, b: str | None) -> float:
    """How alike two names are, from 0 to 1, after `name_key`. Word order is ignored."""
    ka, kb = name_key(a), name_key(b)
    if not ka or not kb:
        return 0.0
    if ka == kb:
        return 1.0
    in_order = SequenceMatcher(None, ka, kb).ratio()
    sorted_a, sorted_b = " ".join(sorted(ka.split())), " ".join(sorted(kb.split()))
    any_order = SequenceMatcher(None, sorted_a, sorted_b).ratio()
    return round(max(in_order, any_order), 3)


def tax_key(tax_id: str | None) -> str:
    return re.sub(r"\D", "", tax_id or "")


def _street_key(street: str | None) -> str:
    words = re.sub(r"[^a-z0-9 ]", " ", (street or "").lower()).split()
    return " ".join(_STREET_WORDS.get(w, w) for w in words)


def _compare(a: str, b: str) -> Verdict:
    if not a or not b:
        return "missing"
    return "same" if a == b else "different"


def address_verdict(a: Insured, b: Insured) -> Verdict:
    """The same street and ZIP code (its first five digits)."""
    street_a, street_b = _street_key(a.street), _street_key(b.street)
    zip_a, zip_b = (a.postal_code or "")[:5], (b.postal_code or "")[:5]
    if not (street_a and zip_a) or not (street_b and zip_b):
        return "missing"
    return "same" if (street_a, zip_a) == (street_b, zip_b) else "different"


def describe(insured: Insured) -> dict[str, Any]:
    """What was compared, as it stood, for the finding's basis."""
    return {
        "insured_id": str(insured.id),
        "legal_name": insured.legal_name,
        "tax_id": insured.tax_id,
        "street": insured.street,
        "city": insured.city,
        "state": insured.state,
        "postal_code": insured.postal_code,
    }


@dataclass(frozen=True)
class Match:
    """How one insured compares with another."""

    strength: Literal["exact", "near"]
    tax_id: Verdict
    name_similarity: float
    names_equal: bool
    address: Verdict

    def basis(self, this: Insured, other: Insured) -> dict[str, Any]:
        return {
            "match": self.strength,
            "tax_id": self.tax_id,
            "name_similarity": self.name_similarity,
            "names_equal": self.names_equal,
            "address": self.address,
            "this": describe(this),
            "other": describe(other),
        }

    def signature_with(self, this: Insured, other: Insured) -> tuple[str, ...]:
        """What a person's earlier answer was about: the kind of match and the values
        compared, as they read once normalised. Asked again only if one of them changes."""
        return (self.strength, *_values(describe(this)), *_values(describe(other)))


def compare(this: Insured, other: Insured) -> Match | None:
    """The match between two insureds, or None when they are not alike enough to ask."""
    tax = _compare(tax_key(this.tax_id), tax_key(other.tax_id))
    names_equal = bool(name_key(this.legal_name)) and (
        name_key(this.legal_name) == name_key(other.legal_name)
    )
    similarity = name_similarity(this.legal_name, other.legal_name)
    address = address_verdict(this, other)
    if tax == "same" and names_equal:
        return Match("exact", tax, similarity, names_equal, address)
    if (
        tax == "same"
        or names_equal
        or (address == "same" and similarity >= NEAR_NAME_SAME_ADDRESS)
        or (tax == "missing" and similarity >= NEAR_NAME)
    ):
        return Match("near", tax, similarity, names_equal, address)
    return None


def _values(side: dict[str, Any]) -> tuple[str, ...]:
    return (
        name_key(side.get("legal_name")),
        tax_key(side.get("tax_id")),
        _street_key(side.get("street")),
        str(side.get("postal_code") or "")[:5],
    )


def signature_of(basis: dict[str, Any]) -> tuple[str, ...]:
    """`Match.signature_with` read back from a stored basis."""
    return (
        str(basis.get("match")),
        *_values(basis.get("this") or {}),
        *_values(basis.get("other") or {}),
    )


def strength_order(match: Match) -> tuple[int, int, float, int]:
    """Best first: exact, then the same tax ID, then the closest name, then the address."""
    return (
        0 if match.strength == "exact" else 1,
        0 if match.tax_id == "same" else 1,
        -match.name_similarity,
        0 if match.address == "same" else 1,
    )
