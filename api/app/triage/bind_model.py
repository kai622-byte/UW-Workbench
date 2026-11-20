"""The likelihood model (depth contract D6, DP15): a fitted model of binding, loaded from
a file as a draft `bind_model` version, submitted and approved like the score settings.

The file (format 1) is a logistic regression of "a quoted submission binds": an
intercept and one term per input, each input one the workbench holds at triage, named
from the registry below (the file cannot define one). Nothing here fits or refits a
model: it is fitted at work; at home a placeholder fitted on the synthetic history proves
the plumbing and says it is synthetic.

With an approved version, the probability takes the place of section 9b's adjusted
ratio in the hit-ratio factor, capped as before. If any input is missing the model is
not evaluated and section 9b stands, naming what was missing (missing is not zero).
The workbench never rates: no premium is read and none is produced.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import uuid
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity
from app.enums import BindModelKind, ConfigKind, VersionOrigin, VersionStatus
from app.models import BindModel, ConfigVersion, User
from app.rules.loader import current_version, next_number

FORMAT = 1
MAX_BYTES = 1024 * 1024


class ModelRefused(ValueError):
    """Why a model file cannot be loaded: every fault found, in words."""

    def __init__(self, faults: list[str]) -> None:
        self.faults = faults
        super().__init__("; ".join(faults))


@dataclass(frozen=True)
class InputSpec:
    kind: str  # "number" or "choice"
    label: str
    choices: tuple[str, ...] | None = None
    hit_ratio: bool = False


# The inputs a model may read, worded by code. A new one is added here, never in a file.
REGISTRY: dict[str, InputSpec] = {
    "broker_hit_ratio_vs_book": InputSpec(
        "number", "Broker's hit ratio against the book", hit_ratio=True
    ),
    "office_hit_ratio_vs_book": InputSpec(
        "number", "Office's hit ratio against the book", hit_ratio=True
    ),
    "days_to_effective_date": InputSpec("number", "Days from receipt to the effective date"),
    "is_renewal": InputSpec("choice", "Renewal", ("yes", "no")),
    "line_count": InputSpec("number", "Lines requested"),
    "broker_kind": InputSpec("choice", "Broker kind", ("retailer", "wholesaler")),
    "industry_segment": InputSpec("choice", "Industry segment"),
    "industry_type": InputSpec("choice", "Industry type"),
}
_RATING_WORDS = {"premium", "rate", "rating", "price", "pricing", "indicated"}
_TOP = {
    "format", "kind", "name", "description", "target", "fitted_on", "hit_ratio", "intercept",
    "inputs",
}  # fmt: skip
_FITTED_ON = {"synthetic", "outcomes", "bound", "from", "to", "source", "method"}
_ENCODINGS = {
    "linear": {"name", "encoding", "coefficient", "clamp", "transform", "center"},
    "bands": {"name", "encoding", "bands"},
    "categorical": {"name", "encoding", "reference", "levels", "other"},
}


def _number(value: Any) -> bool:
    return (
        isinstance(value, int | float)
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _rating_word(text: str) -> bool:
    return bool(set(re.split(r"[^a-z]+", text.lower())) & _RATING_WORDS)


def _check_input(n: int, item: Any, faults: list[str]) -> str | None:
    where = f"input {n}"
    if not isinstance(item, dict):
        faults.append(f"{where} is not an object")
        return None
    name = item.get("name")
    if not isinstance(name, str):
        faults.append(f"{where} has no name")
        return None
    where = f"input {name}"
    if _rating_word(name):
        faults.append(f"{where}: the workbench never rates; no premium, rate or price is read")
    spec = REGISTRY.get(name)
    if spec is None:
        faults.append(f"{where} is not one the workbench reads")
        return name
    encoding = item.get("encoding")
    if encoding not in _ENCODINGS:
        faults.append(f"{where}: unknown encoding {encoding!r}")
        return name
    unknown = set(item) - _ENCODINGS[encoding]
    if unknown:
        faults.append(f"{where}: unknown keys {', '.join(sorted(unknown))}")
    if spec.kind == "number" and encoding not in ("linear", "bands"):
        faults.append(f"{where}: a number takes linear or bands")
    if spec.kind == "choice" and encoding != "categorical":
        faults.append(f"{where}: a choice takes categorical")
    if encoding == "linear":
        if not _number(item.get("coefficient")):
            faults.append(f"{where}: coefficient must be a number")
        clamp = item.get("clamp")
        if clamp is not None and not (
            isinstance(clamp, list)
            and len(clamp) == 2
            and all(_number(x) for x in clamp)
            and clamp[0] < clamp[1]
        ):
            faults.append(f"{where}: clamp must be [low, high] with low below high")
        transform = item.get("transform", "none")
        if transform not in ("none", "log1p"):
            faults.append(f"{where}: transform must be none or log1p")
        if transform == "log1p" and not (
            isinstance(clamp, list) and _number(clamp[0]) and clamp[0] >= 0
        ):
            faults.append(f"{where}: log1p needs a clamp whose low is 0 or more")
        if "center" in item and not _number(item["center"]):
            faults.append(f"{where}: center must be a number")
    elif encoding == "bands":
        bands = item.get("bands")
        if not isinstance(bands, list) or not bands:
            faults.append(f"{where}: bands must be a list")
        else:
            previous: Any = "start"
            for i, band in enumerate(bands):
                if not isinstance(band, dict) or set(band) != {"from", "below", "coefficient"}:
                    faults.append(f"{where}: band {i + 1} needs from, below and coefficient")
                    break
                if not _number(band["coefficient"]):
                    faults.append(f"{where}: band {i + 1} coefficient must be a number")
                low, high = band["from"], band["below"]
                if previous == "start":
                    if low is not None:
                        faults.append(f"{where}: the first band must start open (from null)")
                elif low != previous:
                    faults.append(f"{where}: band {i + 1} leaves a gap or overlaps")
                bad_low = low is not None and not _number(low)
                if bad_low or (high is not None and not _number(high)):
                    faults.append(f"{where}: band {i + 1} edges must be numbers or null")
                if (
                    low is not None
                    and high is not None
                    and _number(low)
                    and _number(high)
                    and low >= high
                ):
                    faults.append(f"{where}: band {i + 1} is empty")
                if high is None and i != len(bands) - 1:
                    faults.append(f"{where}: only the last band may end open")
                previous = high
            if previous is not None and previous != "start":
                faults.append(f"{where}: the last band must end open (below null)")
    else:
        levels = item.get("levels")
        reference = item.get("reference")
        if not isinstance(reference, str):
            faults.append(f"{where}: reference must be a level")
        if not isinstance(levels, dict) or not levels:
            faults.append(f"{where}: levels must name one or more levels")
        elif isinstance(reference, str):
            if reference in levels:
                faults.append(f"{where}: levels must not hold the reference")
            for level, coefficient in levels.items():
                if not _number(coefficient):
                    faults.append(f"{where}: level {level} coefficient must be a number")
                if _rating_word(str(level)):
                    faults.append(f"{where}: level {level} names a premium, rate or price")
            if spec.choices:
                for level in [reference, *levels]:
                    if level not in spec.choices:
                        faults.append(f"{where}: {level!r} is not one of {', '.join(spec.choices)}")
        if "other" in item and not _number(item["other"]):
            faults.append(f"{where}: other must be a number")
    return name


def parse(raw: bytes) -> dict[str, Any]:
    """The model file, checked (format 1). Raises `ModelRefused` naming every fault."""
    if len(raw) > MAX_BYTES:
        raise ModelRefused(["The file is larger than 1 MB"])
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ModelRefused(["The file is not JSON"]) from None
    if not isinstance(data, dict):
        raise ModelRefused(["The file is not one JSON object"])
    faults: list[str] = []
    unknown = set(data) - _TOP
    if unknown:
        faults.append(f"unknown keys {', '.join(sorted(unknown))}")
    for key in _TOP - {"hit_ratio"}:
        if key not in data:
            faults.append(f"{key} is missing")
    if data.get("format") != FORMAT:
        faults.append(f"format must be {FORMAT}")
    if data.get("kind") != BindModelKind.FITTED.value:
        faults.append("kind must be fitted")
    name = data.get("name")
    if not isinstance(name, str) or not 1 <= len(name) <= 200:
        faults.append("name must be 1 to 200 characters")
    if not isinstance(data.get("description"), str):
        faults.append("description must be text")
    if data.get("target") != {"event": "bound", "among": "quoted"}:
        faults.append('target must be {"event": "bound", "among": "quoted"}')
    if not _number(data.get("intercept")):
        faults.append("intercept must be a number")
    fitted = data.get("fitted_on")
    if not isinstance(fitted, dict):
        faults.append("fitted_on is missing")
    else:
        if set(fitted) - _FITTED_ON:
            faults.append(f"fitted_on: unknown keys {', '.join(sorted(set(fitted) - _FITTED_ON))}")
        if not isinstance(fitted.get("synthetic"), bool):
            faults.append("fitted_on.synthetic must be true or false")
        outcomes, bound = fitted.get("outcomes"), fitted.get("bound")
        if not isinstance(outcomes, int) or isinstance(outcomes, bool) or outcomes < 1:
            faults.append("fitted_on.outcomes must be 1 or more")
        elif not isinstance(bound, int) or isinstance(bound, bool) or not 0 <= bound <= outcomes:
            faults.append("fitted_on.bound must be between 0 and outcomes")
        dates = []
        for key in ("from", "to"):
            try:
                dates.append(date.fromisoformat(str(fitted.get(key))))
            except ValueError:
                faults.append(f"fitted_on.{key} must be a date")
        if len(dates) == 2 and dates[0] > dates[1]:
            faults.append("fitted_on.from must be on or before fitted_on.to")
        if not isinstance(fitted.get("source"), str) or not fitted.get("source"):
            faults.append("fitted_on.source must say where the outcomes came from")
        if "method" in fitted and not isinstance(fitted["method"], str):
            faults.append("fitted_on.method must be text")
    inputs = data.get("inputs")
    names: list[str] = []
    if not isinstance(inputs, list) or not inputs:
        faults.append("inputs must list one or more inputs")
    else:
        for n, item in enumerate(inputs, start=1):
            found = _check_input(n, item, faults)
            if found is not None:
                if found in names:
                    faults.append(f"input {found} appears twice")
                names.append(found)
    uses_ratio = any(REGISTRY[x].hit_ratio for x in names if x in REGISTRY)
    window = data.get("hit_ratio")
    if uses_ratio and window is None:
        faults.append("hit_ratio is missing: a hit-ratio input needs its window and k")
    if window is not None:
        if not uses_ratio:
            faults.append("hit_ratio is given but no input reads a hit ratio")
        elif not isinstance(window, dict) or set(window) != {"window_months", "k"}:
            faults.append("hit_ratio must give window_months and k")
        else:
            months, k = window["window_months"], window["k"]
            if not isinstance(months, int) or isinstance(months, bool) or not 1 <= months <= 60:
                faults.append("hit_ratio.window_months must be 1 to 60")
            if not _number(k) or k <= 0:
                faults.append("hit_ratio.k must be more than 0")
    if faults:
        raise ModelRefused(faults)
    return data


# -- versions --------------------------------------------------------------------------


def waiting_version(db: Session, organisation_id: uuid.UUID) -> ConfigVersion | None:
    """A draft or submitted model version, if one waits."""
    found: ConfigVersion | None = db.scalar(
        select(ConfigVersion)
        .where(
            ConfigVersion.organisation_id == organisation_id,
            ConfigVersion.kind == ConfigKind.BIND_MODEL,
            ConfigVersion.status.in_((VersionStatus.DRAFT, VersionStatus.SUBMITTED)),
        )
        .order_by(ConfigVersion.number.desc())
        .limit(1)
    )
    return found


def load(
    db: Session,
    user: User,
    raw: bytes,
    filename: str,
    origin: VersionOrigin = VersionOrigin.UPLOAD,
) -> ConfigVersion:
    """Load a fitted model file as a draft version. It changes no score until approved.
    Refused while another model version waits, or when the file is refused."""
    org = user.organisation_id
    waiting = waiting_version(db, org)
    if waiting is not None:
        raise ModelRefused(
            [f"likelihood model version {waiting.number} is already {waiting.status}"]
        )
    data = parse(raw)
    based_on = current_version(db, org, ConfigKind.BIND_MODEL)
    version = ConfigVersion(
        id=uuid.uuid4(),
        organisation_id=org,
        kind=ConfigKind.BIND_MODEL,
        number=next_number(db, org, ConfigKind.BIND_MODEL),
        status=VersionStatus.DRAFT,
        origin=origin,
        based_on_version_id=based_on.id if based_on else None,
        created_by_user_id=user.id,
    )
    db.add(version)
    db.flush()
    db.add(
        BindModel(
            organisation_id=org,
            version_id=version.id,
            kind=BindModelKind.FITTED,
            inputs=[item["name"] for item in data["inputs"]],
            coefficients=data,
            fitted_on=data["fitted_on"],
            filename=filename[:300],
            sha256=hashlib.sha256(raw).hexdigest(),
        )
    )
    db.flush()
    synthetic = " (fitted on synthetic outcomes)" if data["fitted_on"]["synthetic"] else ""
    activity.record(
        db,
        organisation_id=org,
        action="config.drafted",
        subject_type="config_version",
        subject_id=version.id,
        summary=(
            f"Loaded {filename} as likelihood model version {version.number}, a draft{synthetic}"
        ),
        user=user,
        details={"kind": ConfigKind.BIND_MODEL.value, "number": version.number},
    )
    return version


def model_of(db: Session, version: ConfigVersion) -> BindModel | None:
    found: BindModel | None = db.scalar(
        select(BindModel).where(
            BindModel.version_id == version.id,
            BindModel.organisation_id == version.organisation_id,
        )
    )
    return found


def current(db: Session, organisation_id: uuid.UUID) -> tuple[ConfigVersion, BindModel] | None:
    """The approved model, when there is one of kind fitted."""
    version = current_version(db, organisation_id, ConfigKind.BIND_MODEL)
    if version is None:
        return None
    model = model_of(db, version)
    if model is None or model.kind != BindModelKind.FITTED:
        return None
    return version, model


# -- scoring ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Read:
    """An input's value as read, or why it is missing, with what stands behind it."""

    value: Any
    missing: str | None = None
    behind: dict[str, Any] | None = None


def band_words(band: dict[str, Any]) -> str:
    low, high = band["from"], band["below"]
    if low is None:
        return f"under {high:g}"
    if high is None:
        return f"{low:g} and over"
    return f"{low:g} to under {high:g}"


def _term(item: dict[str, Any], value: Any) -> tuple[float, str] | None:
    """The term an input gives, with the value as used; None if it cannot be scored."""
    encoding = item["encoding"]
    if encoding == "linear":
        x = float(value)
        clamp = item.get("clamp")
        if clamp:
            x = min(max(x, clamp[0]), clamp[1])
        used = x
        if item.get("transform", "none") == "log1p":
            x = math.log1p(x)
        return float(item["coefficient"]) * (x - float(item.get("center", 0))), f"{used:g}"
    if encoding == "bands":
        x = float(value)
        for band in item["bands"]:
            if (band["from"] is None or x >= band["from"]) and (
                band["below"] is None or x < band["below"]
            ):
                return float(band["coefficient"]), band_words(band)
        return None
    level = str(value)
    if level == item["reference"]:
        return 0.0, level
    if level in item["levels"]:
        return float(item["levels"][level]), level
    if "other" in item:
        return float(item["other"]), f"{level} (other)"
    return None


def score(
    version: ConfigVersion,
    model: BindModel,
    reads: dict[str, Read],
    book_average: Decimal | None,
    factor_of: Any,
) -> dict[str, Any]:
    """Work out the likelihood from the model's inputs (format 1, section 3). Returns the
    model's part of the score's factors; `evaluated` says whether it stood."""
    data = model.coefficients
    head = {
        "version_id": str(version.id),
        "number": version.number,
        "name": data.get("name"),
        "description": data.get("description"),
        "fitted_on": model.fitted_on,
        "synthetic": bool(model.fitted_on.get("synthetic")),
    }
    inputs: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    eta = float(data["intercept"])
    for item in data["inputs"]:
        name = item["name"]
        spec = REGISTRY[name]
        read = reads.get(name) or Read(None, "not read")
        entry: dict[str, Any] = {"name": name, "label": spec.label, "value": read.value}
        if read.behind:
            entry["behind"] = read.behind
        if read.missing or read.value is None:
            missing.append({"name": name, "label": spec.label, "why": read.missing or "unknown"})
            inputs.append(entry)
            continue
        found = _term(item, read.value)
        if found is None:
            missing.append(
                {"name": name, "label": spec.label, "why": f"{read.value} has no term in the model"}
            )
            inputs.append(entry)
            continue
        term, used = found
        eta += term
        entry.update(
            used=used,
            term=f"{term:.4f}",
            direction="raises" if term > 0 else "lowers" if term < 0 else "none",
        )
        inputs.append(entry)
    if missing or book_average is None:
        if book_average is None and not missing:
            missing.append(
                {"name": "book", "label": "The book", "why": "no quotes to compare with"}
            )
        return {**head, "evaluated": False, "inputs": inputs, "missing": missing}
    # A stable logistic: exp() of a large positive number would overflow.
    logistic = 1 / (1 + math.exp(-eta)) if eta >= 0 else math.exp(eta) / (1 + math.exp(eta))
    p = Decimal(logistic).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    from app.triage import settings as score_settings

    s = score_settings
    raw = s.HIT_RATIO_MIDDLE + s.HIT_RATIO_POINTS_PER_PERCENT * (p - book_average) * 100
    factor = factor_of(p, book_average)
    return {
        **head,
        "evaluated": True,
        "inputs": inputs,
        "intercept": f"{float(data['intercept']):.4f}",
        "eta": f"{eta:.4f}",
        "probability": str(p),
        "book_average": str(book_average.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)),
        "factor_before_cap": str(raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        "factor": str(factor),
        "capped": factor != raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
    }


def window(model: BindModel) -> tuple[int, Decimal]:
    """The months and k the model's hit-ratio inputs were fitted with."""
    found = model.coefficients.get("hit_ratio") or {}
    return int(found.get("window_months", 24)), Decimal(str(found.get("k", 10)))
