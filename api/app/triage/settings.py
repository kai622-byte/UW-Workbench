"""The score settings, in versions (contract sections 4.2 and 6, decisions C3, P15).

A version of the score settings is a draft the CUO edits, then submits; it applies once
the head of the profit centre approves it (`app.approval`, the one owner of approval).
A draft changes no score. Approving one changes no score either until the submissions
are re-scored: each score names the settings version it used.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity
from app.enums import ActorType, ConfigKind, ScoreComponent, VersionOrigin, VersionStatus
from app.models import ConfigVersion, ScoreSettings, User
from app.rules.loader import current_version, next_number
from app.rules.versions import lock_draft
from app.triage import tiers

# The first settings of structure 2 (depth contract T12, T15, T5): the flag score holds the
# whole weight; 10 points for a passage with a green flag, 15 off for one with a red flag;
# Preferred 3, Considered 2, Undesirable 1; k = 10 and a minimum of 10 quotes.
FIRST: dict[str, Any] = {
    "components": [
        {"key": ScoreComponent.FLAGS.value, "on": True, "weight": Decimal(100)},
        {"key": ScoreComponent.HIT_RATIO.value, "on": False, "weight": Decimal(0)},
        {"key": ScoreComponent.LIKELIHOOD_TO_BIND.value, "on": False, "weight": Decimal(0)},
        {"key": ScoreComponent.PROFITABILITY.value, "on": False, "weight": Decimal(0)},
    ],
    "tier_values": dict(tiers.FIRST_VALUES),
    "points_prefer": Decimal(10),
    "points_flag": Decimal(15),
    "hit_ratio_k": Decimal(10),
    "hit_ratio_min_quotes": 10,
}
NUMBERS = ("points_prefer", "points_flag", "hit_ratio_k", "hit_ratio_min_quotes")
# The largest number the column holding the minimum number of quotes takes.
_LARGEST_COUNT = 2_147_483_647
COMPONENT_WORDS: dict[str, str] = {
    ScoreComponent.FLAGS: "Flag score",
    ScoreComponent.HIT_RATIO: "Hit ratio",
    ScoreComponent.LIKELIHOOD_TO_BIND: "Likelihood to bind",
    ScoreComponent.PROFITABILITY: "Profitability",
}
# Drawn "Not available yet" (T15): no code works them out, so neither can be ticked.
NOT_AVAILABLE = (ScoreComponent.LIKELIHOOD_TO_BIND, ScoreComponent.PROFITABILITY)

# The hit ratio factor (plan section 9b): 50 at the book average, 2 points per
# percentage point, held between 25 and 75. Fixed in code, as the plan states them.
HIT_RATIO_MIDDLE = Decimal(50)
HIT_RATIO_POINTS_PER_PERCENT = Decimal(2)
HIT_RATIO_FLOOR = Decimal(25)
HIT_RATIO_CEILING = Decimal(75)
HIT_RATIO_MONTHS = 24


class SettingsRefused(ValueError):
    """Why the settings cannot be taken, one line per problem."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("; ".join(problems))


@dataclass(frozen=True)
class Component:
    key: ScoreComponent
    on: bool
    weight: Decimal

    @property
    def label(self) -> str:
        return COMPONENT_WORDS[self.key]

    @property
    def available(self) -> bool:
        return self.key not in NOT_AVAILABLE

    @property
    def always_on(self) -> bool:
        return self.key == ScoreComponent.FLAGS


@dataclass(frozen=True)
class Settings:
    """The numbers of one version, as plain values. Structure 2 holds the components and
    the tier values; structure 1 (whole-path section 6) the three weights and the tier
    points, read only to show a version kept from before (depth contract 20.2)."""

    version_id: uuid.UUID
    number: int
    structure: int
    points_prefer: Decimal
    points_flag: Decimal
    hit_ratio_k: Decimal
    hit_ratio_min_quotes: int
    components: tuple[Component, ...] = ()
    tier_values: dict[str, Decimal] = field(default_factory=dict)
    weight_appetite: Decimal | None = None
    weight_profitability: Decimal | None = None
    weight_hit_ratio: Decimal | None = None
    tier_points: dict[str, Decimal] | None = None

    @classmethod
    def of(cls, version: ConfigVersion, row: ScoreSettings) -> Settings:
        structure = 1 if row.structure is None else int(row.structure)
        common: dict[str, Any] = {
            "version_id": version.id,
            "number": version.number,
            "structure": structure,
            "points_prefer": Decimal(row.points_prefer),
            "points_flag": Decimal(row.points_flag),
            "hit_ratio_k": Decimal(row.hit_ratio_k),
            "hit_ratio_min_quotes": int(row.hit_ratio_min_quotes),
        }
        if structure == 1:
            return cls(
                **common,
                weight_appetite=Decimal(row.weight_appetite or 0),
                weight_profitability=Decimal(row.weight_profitability or 0),
                weight_hit_ratio=Decimal(row.weight_hit_ratio or 0),
                tier_points={str(k): Decimal(str(v)) for k, v in (row.tier_points or {}).items()},
            )
        return cls(
            **common,
            components=tuple(
                Component(ScoreComponent(c["key"]), bool(c["on"]), Decimal(str(c["weight"])))
                for c in row.components or []
            ),
            tier_values={str(k): Decimal(str(v)) for k, v in (row.tier_values or {}).items()},
        )

    @property
    def scorable(self) -> bool:
        """Whether a submission may be scored under it: only structure 2 (20.2)."""
        return self.structure == 2

    def component(self, key: ScoreComponent) -> Component | None:
        return next((c for c in self.components if c.key == key), None)

    def values(self) -> dict[str, Any]:
        """The values a draft is started or edited from."""
        return {
            "components": [
                {"key": c.key.value, "on": c.on, "weight": c.weight} for c in self.components
            ],
            "tier_values": dict(self.tier_values),
            **{n: getattr(self, n) for n in NUMBERS},
        }


def row_of(db: Session, version: ConfigVersion) -> ScoreSettings | None:
    found: ScoreSettings | None = db.scalar(
        select(ScoreSettings).where(
            ScoreSettings.organisation_id == version.organisation_id,
            ScoreSettings.version_id == version.id,
        )
    )
    return found


def settings_of(db: Session, version: ConfigVersion) -> Settings | None:
    row = row_of(db, version)
    return Settings.of(version, row) if row is not None else None


def current(db: Session, organisation_id: uuid.UUID) -> Settings | None:
    """The approved settings, of either structure, or None before any are approved."""
    version = current_version(db, organisation_id, ConfigKind.SCORE_SETTINGS)
    return settings_of(db, version) if version is not None else None


def draft_version(db: Session, organisation_id: uuid.UUID) -> ConfigVersion | None:
    """The draft or submitted version waiting to become current, if there is one."""
    found: ConfigVersion | None = db.scalar(
        select(ConfigVersion)
        .where(
            ConfigVersion.organisation_id == organisation_id,
            ConfigVersion.kind == ConfigKind.SCORE_SETTINGS,
            ConfigVersion.status.in_((VersionStatus.DRAFT, VersionStatus.SUBMITTED)),
        )
        .order_by(ConfigVersion.number.desc())
        .limit(1)
    )
    return found


def _number(problems: list[str], name: str, raw: Any) -> Decimal | None:
    try:
        number = Decimal(str(raw))
    except (ArithmeticError, ValueError):
        problems.append(f"{name} is not a number")
        return None
    if not number.is_finite() or number < 0:
        problems.append(f"{name} must be zero or more")
        return None
    # Checked as it will be stored, so what passes is what is kept.
    try:
        return number.quantize(Decimal("0.01"))
    except ArithmeticError:
        problems.append(f"{name} is too large")
        return None


def _components(problems: list[str], raw: Any) -> list[dict[str, Any]]:
    """Every component once, in the vocabulary's order, ticked and weighed (T15, T17)."""
    given: dict[str, dict[str, Any]] = {}
    if not isinstance(raw, list | tuple):
        problems.append("the components are not a list")
        raw = []
    for item in raw:
        if not isinstance(item, dict):
            problems.append("a component is not a key, a tick and a weight")
            continue
        key = str(item.get("key", "")).strip()
        try:
            component = ScoreComponent(key)
        except ValueError:
            problems.append(f"no component called {key!r}")
            continue
        if component.value in given:
            problems.append(f"{COMPONENT_WORDS[component].lower()} is given twice")
            continue
        weight = _number(problems, f"the weight of {COMPONENT_WORDS[component].lower()}",
                         (item or {}).get("weight", 0))  # fmt: skip
        if weight is None:
            continue
        if weight > 100:
            problems.append(f"the weight of {COMPONENT_WORDS[component].lower()} is above 100")
        given[component.value] = {"key": component.value, "on": bool(item.get("on")),
                                  "weight": weight}  # fmt: skip
    out = [
        given.get(c.value, {"key": c.value, "on": False, "weight": Decimal(0)})
        for c in ScoreComponent
    ]
    by_key = {c["key"]: c for c in out}
    flags = by_key[ScoreComponent.FLAGS.value]
    if not flags["on"]:
        problems.append("the flag score is always ticked")
    elif flags["weight"] <= 0:
        problems.append("the flag score needs a weight above zero")
    for key in NOT_AVAILABLE:
        if by_key[key.value]["on"]:
            problems.append(f"{COMPONENT_WORDS[key].lower()} is not available yet")
    if (
        by_key[ScoreComponent.HIT_RATIO.value]["on"]
        and by_key[ScoreComponent.LIKELIHOOD_TO_BIND.value]["on"]
    ):
        problems.append(
            "the hit ratio and the likelihood to bind cannot both be ticked: the likelihood to "
            "bind rests on the hit ratio alone"
        )
    return out


def _tier_values(problems: list[str], raw: Any) -> dict[str, Decimal]:
    """A value for each of Preferred, Considered and Undesirable, best highest (T5)."""
    if raw is not None and not isinstance(raw, dict):
        problems.append("the tier values are not a value for each tier")
        raw = {}
    given = dict(raw or {})
    out: dict[str, Decimal] = {}
    for tier in tiers.VALUED:
        if tier.value not in given:
            problems.append(f"{tiers.word(tier)} needs a value")
            continue
        number = _number(problems, f"the value of {tiers.word(tier)}", given[tier.value])
        if number is not None:
            if number > 100:
                problems.append(f"the value of {tiers.word(tier)} is above 100")
            out[tier.value] = number
    extra = sorted(set(given) - {t.value for t in tiers.VALUED})
    for key in extra:
        problems.append(
            "N/A has no value: it is left out of the average"
            if key == "na"
            else f"{key!r} is not a tier with a value"
        )
    if len(out) == len(tiers.VALUED):
        ordered = [out[t.value] for t in tiers.VALUED]
        if not ordered[0] > ordered[1] > ordered[2]:
            problems.append("Preferred must have the highest value and Undesirable the lowest")
    return out


def check(values: dict[str, Any]) -> dict[str, Any]:
    """The values of structure 2 as stored, or `SettingsRefused` naming every problem."""
    problems: list[str] = []
    out: dict[str, Any] = {}
    for name in NUMBERS:
        number = _number(problems, name.replace("_", " "), values.get(name))
        if number is None:
            continue
        if name != "hit_ratio_min_quotes":
            out[name] = number
        elif number != number.to_integral_value() or Decimal(str(values.get(name))) != number:
            problems.append("the minimum number of quotes is a whole number")
        elif number > _LARGEST_COUNT:
            problems.append(f"the minimum number of quotes is at most {_LARGEST_COUNT}")
        else:
            out[name] = int(number)
    if any(out.get(n, 0) > 100 for n in ("points_prefer", "points_flag")):
        problems.append("points for a passage cannot be more than 100")
    out["components"] = _components(problems, values.get("components"))
    out["tier_values"] = _tier_values(problems, values.get("tier_values"))
    if problems:
        raise SettingsRefused(problems)
    return out


def digest(settings: Settings) -> str:
    """The numbers a version holds now, as a digest: a replay keeps it, so submitting can
    tell whether the numbers replayed are the numbers held (depth contract T15)."""
    import hashlib
    import json

    held = _shown(settings.values()) if settings.scorable else {"structure": 1}
    return hashlib.sha256(json.dumps(held, sort_keys=True).encode()).hexdigest()


def problems_of(settings: Settings) -> list[str]:
    """What keeps a version from being submitted or approved: an earlier structure, or
    values its structure does not allow."""
    if not settings.scorable:
        return [
            f"score settings version {settings.number} is of the earlier structure: edit it, "
            "which gives it the components and the tier values, or discard it"
        ]
    try:
        check(settings.values())
    except SettingsRefused as exc:
        return exc.problems
    return []


def _cents(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def stored(values: dict[str, Any]) -> dict[str, Any]:
    return {
        **{n: values[n] for n in NUMBERS},
        "structure": 2,
        "components": [{**c, "weight": str(_cents(c["weight"]))} for c in values["components"]],
        "tier_values": {k: str(_cents(v)) for k, v in values["tier_values"].items()},
        "weight_appetite": None,
        "weight_profitability": None,
        "weight_hit_ratio": None,
        "tier_points": None,
    }


def _log(
    db: Session,
    user: User | None,
    version: ConfigVersion,
    action: str,
    summary: str,
    details: dict[str, Any],
) -> None:
    db.flush()
    activity.record(
        db,
        organisation_id=version.organisation_id,
        action=action,
        subject_type="config_version",
        subject_id=version.id,
        summary=summary,
        user=user,
        actor_type=None if user else ActorType.SYSTEM,
        actor_label=None if user else "seed",
        details=details,
    )


def start_values(base: Settings | None) -> dict[str, Any]:
    """A new draft's values: the current version's, or the first settings; a version of
    the earlier structure gives only the numbers both structures hold."""
    if base is None:
        return dict(FIRST)
    if base.scorable:
        return base.values()
    return {**FIRST, **{n: getattr(base, n) for n in NUMBERS}}


def create_draft(
    db: Session,
    user: User,
    values: dict[str, Any] | None = None,
    origin: VersionOrigin = VersionOrigin.MANUAL,
) -> ConfigVersion:
    """Start a draft from `values`, or from the current settings (the first ones when there
    are none). Refused while another draft or submitted version waits."""
    waiting = draft_version(db, user.organisation_id)
    if waiting is not None:
        raise SettingsRefused(
            [f"score settings version {waiting.number} is already {waiting.status}"]
        )
    based_on = current_version(db, user.organisation_id, ConfigKind.SCORE_SETTINGS)
    if values is None:
        values = start_values(settings_of(db, based_on) if based_on else None)
    checked = check(values)
    version = ConfigVersion(
        id=uuid.uuid4(),
        organisation_id=user.organisation_id,
        kind=ConfigKind.SCORE_SETTINGS,
        number=next_number(db, user.organisation_id, ConfigKind.SCORE_SETTINGS),
        status=VersionStatus.DRAFT,
        origin=origin,
        based_on_version_id=based_on.id if based_on else None,
        created_by_user_id=user.id,
    )
    db.add(version)
    db.flush()
    db.add(
        ScoreSettings(
            organisation_id=user.organisation_id, version_id=version.id, **stored(checked)
        )
    )
    _log(
        db,
        user,
        version,
        "config.drafted",
        f"Started score settings version {version.number} as a draft",
        {"kind": ConfigKind.SCORE_SETTINGS.value, "number": version.number},
    )
    return version


def _shown(values: dict[str, Any]) -> dict[str, Any]:
    return {
        **{n: str(values[n]) for n in NUMBERS},
        "components": [
            {"key": c["key"], "on": bool(c["on"]), "weight": str(Decimal(str(c["weight"])))}
            for c in values["components"]
        ],
        "tier_values": {k: str(Decimal(str(v))) for k, v in values["tier_values"].items()},
    }


def edit_draft(db: Session, user: User, version: ConfigVersion, values: dict[str, Any]) -> None:
    """Change a draft's numbers. Only a draft can change; logged with what changed."""
    if version.kind != ConfigKind.SCORE_SETTINGS:
        raise SettingsRefused(["this version does not hold score settings"])
    lock_draft(db, version)
    row = row_of(db, version)
    if row is None:
        raise SettingsRefused(["this version has no score settings"])
    checked = check(values)
    before = Settings.of(version, row)
    was = _shown(before.values()) if before.scorable else {}
    now = _shown(checked)
    changes: dict[str, dict[str, Any]] = {
        name: {"from": was.get(name), "to": value}
        for name, value in now.items()
        if was.get(name) != value
    }
    for name, value in stored(checked).items():
        setattr(row, name, value)
    if changes:
        _log(
            db,
            user,
            version,
            "config.edited",
            f"Changed score settings version {version.number}: "
            + ", ".join(n.replace("_", " ") for n in changes),
            {"changes": changes},
        )


def _n(value: Decimal) -> str:
    return f"{value.normalize():f}" if value == value.to_integral_value() else f"{value:f}"


def _hit_ratio_words(s: Settings) -> str:
    return (
        f"The hit ratio is the broker's quotes bound over quotes issued in the last "
        f"{HIT_RATIO_MONTHS} months, adjusted toward the book average as if the broker had "
        f"{_n(s.hit_ratio_k)} more quotes at the average. It is 50 at the book average and "
        f"moves {_n(HIT_RATIO_POINTS_PER_PERCENT)} points for each percentage point above or "
        f"below, held between {_n(HIT_RATIO_FLOOR)} and {_n(HIT_RATIO_CEILING)}. Below "
        f"{s.hit_ratio_min_quotes} quotes there is not enough history."
    )


def words(s: Settings) -> list[str]:
    """How the score is worked out under `s`, in sentences written by code."""
    if not s.scorable:
        return _words_structure_1(s)
    on = [c for c in s.components if c.on]
    listed = ", ".join(f"{c.label.lower()} (weight {_n(c.weight)})" for c in on)
    values = ", ".join(f"{tiers.word(t)} {_n(s.tier_values[t.value])}" for t in tiers.VALUED
                       if t.value in s.tier_values)  # fmt: skip
    out = [
        "Three readings are worked out apart: the appetite tier, the score and the likelihood "
        "to bind.",
        f"The appetite tier of each line is the worst of the appetite rules that fired on it: "
        f"Undesirable, then N/A, then Considered, then Preferred. The submission's tier is the "
        f"average of its lines' tiers, valued {values}. A line that is N/A, or whose tier is "
        "unknown, is left out. When every line in the average has an expiring premium above "
        "zero, each line weighs by it; otherwise each weighs the same. The average is read "
        "back as the nearest tier, and halfway between two as the lower.",
        (
            f"The score is the weighted average of {listed}."
            if len(on) > 1
            else f"The score is the {listed.split(' (')[0]}."
        )
        + " A ticked component that cannot be worked out counts as 50.",
        f"The flag score starts at 50 for every submission. Each passage of the playbook with "
        f"a green flag adds {_n(s.points_prefer)} points; each with a red flag takes "
        f"{_n(s.points_flag)} off. A passage counts once however many of its rules fire or "
        "flags are spotted. It is held between 0 and 100.",
        _hit_ratio_words(s)
        + (
            " It is part of the score."
            if (c := s.component(ScoreComponent.HIT_RATIO)) is not None and c.on
            else " It is shown as the likelihood to bind and is not part of the score."
        ),
        "When every requested line that is not N/A is Undesirable, or a rule suggests "
        "declining the whole submission, it shows Decline suggested in place of a score. "
        "When a rule that could suggest a decline cannot be evaluated, it shows Needs "
        "information. Nothing is declined except by a person.",
    ]
    return out


def _words_structure_1(s: Settings) -> list[str]:
    tier_points = ", ".join(f"tier {k} {_n(v)}" for k, v in (s.tier_points or {}).items())
    return [
        "Worked out under the earlier structure, which no submission is scored under now.",
        f"The score was the weighted average of three factors, each from 0 to 100: appetite "
        f"fit (weight {_n(s.weight_appetite or Decimal(0))}), profitability (weight "
        f"{_n(s.weight_profitability or Decimal(0))}) and hit ratio (weight "
        f"{_n(s.weight_hit_ratio or Decimal(0))}). A factor that could not be worked out was "
        "left out, and its weight shared among the others.",
        f"Appetite fit started at 50: {_n(s.points_prefer)} points for each Attractive "
        f"passage and {_n(s.points_flag)} off for each Caution one. Profitability was the "
        f"points of the lowest tier among the lines: {tier_points}. The worst line set the "
        "tier.",
    ]
