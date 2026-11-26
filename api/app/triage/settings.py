"""The score settings, in versions (contract sections 4.2 and 6, decisions C3, P15).

A version of the score settings is a draft the CUO edits, then submits; it applies once
the head of the profit centre approves it (`app.approval`, the one owner of approval).
A draft changes no score. Approving one changes no score either until the submissions
are re-scored: each score names the settings version it used.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import activity
from app.enums import ActorType, ConfigKind, VersionOrigin, VersionStatus
from app.models import ConfigVersion, ScoreSettings, User
from app.rules.loader import current_version, next_number
from app.rules.versions import ensure_draft

# The first settings (contract P15): weights 50, 30, 20; 10 points per Attractive
# passage, 15 off per Caution or Adverse one; tier points 90, 65, 40, 15; k = 10 and a
# minimum of 10 quotes.
FIRST: dict[str, Any] = {
    "weight_appetite": Decimal(50),
    "weight_profitability": Decimal(30),
    "weight_hit_ratio": Decimal(20),
    "points_prefer": Decimal(10),
    "points_flag": Decimal(15),
    "tier_points": {"1": Decimal(90), "2": Decimal(65), "3": Decimal(40), "4": Decimal(15)},
    "hit_ratio_k": Decimal(10),
    "hit_ratio_min_quotes": 10,
}
NUMBERS = (
    "weight_appetite",
    "weight_profitability",
    "weight_hit_ratio",
    "points_prefer",
    "points_flag",
    "hit_ratio_k",
    "hit_ratio_min_quotes",
)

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
class Settings:
    """The numbers of one version, as plain values."""

    version_id: uuid.UUID
    number: int
    weight_appetite: Decimal
    weight_profitability: Decimal
    weight_hit_ratio: Decimal
    points_prefer: Decimal
    points_flag: Decimal
    tier_points: dict[str, Decimal]
    hit_ratio_k: Decimal
    hit_ratio_min_quotes: int

    @classmethod
    def of(cls, version: ConfigVersion, row: ScoreSettings) -> Settings:
        if (
            row.weight_appetite is None
            or row.weight_profitability is None
            or row.weight_hit_ratio is None
            or row.tier_points is None
        ):
            raise ValueError(
                f"score settings version {version.number} is of structure {row.structure}"
                " and holds no weights or tier points"
            )
        return cls(
            version_id=version.id,
            number=version.number,
            weight_appetite=Decimal(row.weight_appetite),
            weight_profitability=Decimal(row.weight_profitability),
            weight_hit_ratio=Decimal(row.weight_hit_ratio),
            points_prefer=Decimal(row.points_prefer),
            points_flag=Decimal(row.points_flag),
            tier_points={str(k): Decimal(str(v)) for k, v in (row.tier_points or {}).items()},
            hit_ratio_k=Decimal(row.hit_ratio_k),
            hit_ratio_min_quotes=int(row.hit_ratio_min_quotes),
        )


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
    """The approved settings, or None before any are approved."""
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


def check(values: dict[str, Any]) -> dict[str, Any]:
    """The values as stored, or `SettingsRefused` naming every problem."""
    problems: list[str] = []
    out: dict[str, Any] = {}
    for name in NUMBERS:
        raw = values.get(name)
        try:
            number = Decimal(str(raw))
        except (ArithmeticError, ValueError):
            problems.append(f"{name.replace('_', ' ')} is not a number")
            continue
        if not number.is_finite() or number < 0:
            problems.append(f"{name.replace('_', ' ')} must be zero or more")
            continue
        out[name] = int(number) if name == "hit_ratio_min_quotes" else number
    if not problems:
        if out["weight_appetite"] + out["weight_profitability"] + out["weight_hit_ratio"] <= 0:
            problems.append("at least one weight must be more than zero")
        if out["points_prefer"] > 100 or out["points_flag"] > 100:
            problems.append("points for a passage cannot be more than 100")
    tiers: dict[str, Decimal] = {}
    for key, raw in dict(values.get("tier_points") or {}).items():
        label = str(key).strip()
        try:
            points = Decimal(str(raw))
        except (ArithmeticError, ValueError):
            problems.append(f"tier {label} has no number of points")
            continue
        if not label:
            problems.append("a tier has no name")
        elif not points.is_finite() or points < 0 or points > 100:
            problems.append(f"tier {label} must have between 0 and 100 points")
        else:
            tiers[label[:40]] = points
    if not tiers:
        problems.append("give points for at least one tier")
    if problems:
        raise SettingsRefused(problems)
    out["tier_points"] = tiers
    return out


def _stored(values: dict[str, Any]) -> dict[str, Any]:
    return {**values, "tier_points": {k: str(v) for k, v in values["tier_points"].items()}}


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


def create_draft(
    db: Session,
    user: User,
    values: dict[str, Any] | None = None,
    origin: VersionOrigin = VersionOrigin.MANUAL,
) -> ConfigVersion:
    """Start a draft from `values`, or from the current settings (P15's when there are
    none). Refused while another draft or submitted version waits."""
    waiting = draft_version(db, user.organisation_id)
    if waiting is not None:
        raise SettingsRefused(
            [f"score settings version {waiting.number} is already {waiting.status}"]
        )
    based_on = current_version(db, user.organisation_id, ConfigKind.SCORE_SETTINGS)
    if values is None:
        base = settings_of(db, based_on) if based_on else None
        values = {n: getattr(base, n) for n in (*NUMBERS, "tier_points")} if base else dict(FIRST)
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
            organisation_id=user.organisation_id, version_id=version.id, **_stored(checked)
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


def edit_draft(db: Session, user: User, version: ConfigVersion, values: dict[str, Any]) -> None:
    """Change a draft's numbers. Only a draft can change; logged with what changed."""
    if version.kind != ConfigKind.SCORE_SETTINGS:
        raise SettingsRefused(["this version does not hold score settings"])
    ensure_draft(version)
    row = row_of(db, version)
    if row is None:
        raise SettingsRefused(["this version has no score settings"])
    checked = check(values)
    before = Settings.of(version, row)
    changes: dict[str, dict[str, Any]] = {
        name: {"from": str(getattr(before, name)), "to": str(checked[name])}
        for name in NUMBERS
        if Decimal(str(getattr(before, name))) != Decimal(str(checked[name]))
    }
    if before.tier_points != checked["tier_points"]:
        changes["tier_points"] = {
            "from": {k: str(v) for k, v in before.tier_points.items()},
            "to": {k: str(v) for k, v in checked["tier_points"].items()},
        }
    for name, value in _stored(checked).items():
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


def words(s: Settings) -> list[str]:
    """How the score is worked out under `s`, in sentences written by code."""
    tiers = ", ".join(f"tier {k} {_n(v)}" for k, v in s.tier_points.items())
    return [
        f"The score is the weighted average of three factors, each from 0 to 100: appetite "
        f"fit (weight {_n(s.weight_appetite)}), profitability (weight "
        f"{_n(s.weight_profitability)}) and hit ratio (weight {_n(s.weight_hit_ratio)}). A "
        "factor that cannot be worked out is left out, and its weight is shared among the "
        "others.",
        f"Appetite fit starts at 50. Each passage of the appetite guide with an Attractive "
        f"rule that applies adds {_n(s.points_prefer)} points; each with a Caution rule, or "
        f"an Adverse rule on one line, takes {_n(s.points_flag)} off, unless the rule names "
        "its own points. A passage counts once however many of its rules apply. Notes do "
        "not move it. It is held between 0 and 100.",
        f"Profitability is the points of the lowest tier among the requested lines, looked "
        f"up by line, the line's governing state and the industry type: {tiers}.",
        f"Hit ratio is the broker's quotes bound over quotes issued in the last "
        f"{HIT_RATIO_MONTHS} months, adjusted toward the book average as if the broker had "
        f"{_n(s.hit_ratio_k)} more quotes at the average. It scores 50 at the book average "
        f"and moves {_n(HIT_RATIO_POINTS_PER_PERCENT)} points for each percentage point above "
        f"or below, held between {_n(HIT_RATIO_FLOOR)} and {_n(HIT_RATIO_CEILING)}. Below "
        f"{s.hit_ratio_min_quotes} quotes it is left out as not enough history.",
        "When every requested line is Adverse, or a rule suggests declining the whole "
        "submission, it shows Decline suggested in place of a score. When a rule that could "
        "suggest a decline cannot be evaluated, it shows Needs information. Nothing is "
        "declined except by a person.",
    ]
