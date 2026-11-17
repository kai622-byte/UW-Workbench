"""Seed step: a few portfolio targets for the as-of year, set by the seeded CUO through the
portfolio's own code (so each is logged as theirs). Invented figures, like the rest."""

from __future__ import annotations

from app.enums import RoleKey, TargetDimension, TargetMeasure
from app.portfolio import targets
from app.portfolio.views import industry_names
from app.schemas import PortfolioTargetIn
from app.seed.context import SeedContext

# (dimension, key, submissions, bound). Industry types are the first two of the current
# appetite guide's, in name order, so nothing here names one by hand.
_LINES = (
    ("general_liability", 220, 24),
    ("commercial_auto", 110, 10),
    ("workers_compensation", 120, 12),
    ("excess", 90, 8),
    ("property", 70, 6),
)
_STATES = (("TX", 80, 8), ("CA", 60, 6))
_INDUSTRY = ((40, 4), (30, 3))


def run(context: SeedContext) -> None:
    db, org = context.db, context.organisation
    owner = next(u for u in context.users.values() if RoleKey.CONFIGURATION_OWNER in u.role_keys)
    year = context.dataset.as_of.year
    names = sorted(industry_names(db, org.id).items(), key=lambda kv: kv[1])
    wanted: list[tuple[TargetDimension, str, int, int]] = [
        *((TargetDimension.LINE, key, s, b) for key, s, b in _LINES),
        *((TargetDimension.STATE, key, s, b) for key, s, b in _STATES),
        *(
            (TargetDimension.INDUSTRY_TYPE, key, s, b)
            for (key, _), (s, b) in zip(names, _INDUSTRY, strict=False)
        ),
    ]
    for dimension, key, submissions, bound in wanted:
        for measure, count in (
            (TargetMeasure.SUBMISSIONS, submissions),
            (TargetMeasure.BOUND, bound),
        ):
            targets.set_target(
                db,
                owner,
                PortfolioTargetIn(
                    year=year, dimension=dimension, key=key, measure=measure, target=count
                ),
            )
    db.flush()
