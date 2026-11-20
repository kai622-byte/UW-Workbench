"""Fit a likelihood model on the synthetic closed history, to prove the plumbing (DP15).

The workbench never fits or refits a model: the one to use is fitted at work, on real
outcomes. This script fits a logistic model of "a quoted submission binds" on the
synthetic history the generator writes, in the file format the workbench loads
(`api/app/triage/bind_model.py`, format 1), and labels it synthetic. The synthetic
history binds its quotes at random, so the fit finds no effect: expect coefficients near
zero. The placeholder in `synth/uw_synth/inputs/likelihood-model.json` was set by hand.

    uv run python -m uw_evals.fit_bind_model --out model.json

Pure Python (iteratively reweighted least squares with a small ridge); no premium, rate
or price is read or produced.
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Callable, Sequence
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import uw_synth

K = 10
WINDOW_MONTHS = 24
DAY_BANDS: list[tuple[float | None, float | None]] = [
    (None, 15), (15, 30), (30, 60), (60, 90), (90, None),
]  # fmt: skip
REFERENCE_BAND = 2  # 30 to under 60 days: the band the others are compared with


def _clamp(x: float, low: float, high: float) -> float:
    return min(max(x, low), high)


def _band(days: float) -> int:
    for i, (low, high) in enumerate(DAY_BANDS):
        if (low is None or days >= low) and (high is None or days < high):
            return i
    raise ValueError(days)


def _solve(a: list[list[float]], b: list[float]) -> list[float]:
    m = [[*row, v] for row, v in zip(a, b, strict=True)]
    for i in range(len(m)):
        pivot = max(range(i, len(m)), key=lambda r: abs(m[r][i]))
        m[i], m[pivot] = m[pivot], m[i]
        for r in range(len(m)):
            if r != i:
                f = m[r][i] / m[i][i]
                m[r] = [x - f * z for x, z in zip(m[r], m[i], strict=True)]
    return [m[i][-1] / m[i][i] for i in range(len(m))]


def fit(rows: Sequence[Sequence[float]], y: Sequence[float], ridge: float = 1e-3) -> list[float]:
    """Logistic regression by IRLS; the first column is the intercept."""
    p = len(rows[0])
    beta = [0.0] * p
    for _ in range(100):
        mu = [1 / (1 + math.exp(-sum(c * x for c, x in zip(beta, r, strict=True)))) for r in rows]
        grad = [
            sum((yi - m) * r[j] for r, yi, m in zip(rows, y, mu, strict=True)) - ridge * beta[j]
            for j in range(p)
        ]
        hessian = [
            [
                sum(m * (1 - m) * r[j] * r[k] for r, m in zip(rows, mu, strict=True))
                + (ridge if j == k else 0.0)
                for k in range(p)
            ]
            for j in range(p)
        ]
        step = _solve(hessian, grad)
        beta = [c + s for c, s in zip(beta, step, strict=True)]
        if max(abs(s) for s in step) < 1e-10:
            break
    return beta


def r4(x: float) -> float:
    return round(x, 4)


def build(seed: int | None = None, as_of: date | None = None) -> dict[str, Any]:
    """The model file fitted on the generator's closed history."""
    kwargs: dict[str, Any] = {}
    if seed is not None:
        kwargs["seed"] = seed
    if as_of is not None:
        kwargs["as_of"] = as_of
    data = uw_synth.generate(**kwargs)
    office_of = {p.id: p.office_id for b in data.brokers for p in b.producers}
    kind_of = {b.id: str(b.kind) for b in data.brokers}
    quoted = [h for h in data.history if h.quoted_on is not None]

    def adjusted(h: Any, key: Callable[[Any], Any]) -> tuple[float, float] | None:
        """The group's adjusted ratio and the book average over the window before the
        submission arrived, counting only outcomes known by then."""
        since = h.received_on - timedelta(days=round(WINDOW_MONTHS * 30.44))
        prior = [
            o for o in quoted if since <= o.quoted_on < h.received_on and o.ended_on < h.received_on
        ]
        if not prior:
            return None
        average = sum(o.ending == "bound" for o in prior) / len(prior)
        mine = [o for o in prior if key(o) == key(h)]
        return (sum(o.ending == "bound" for o in mine) + K * average) / (len(mine) + K), average

    rows: list[list[float]] = []
    y: list[float] = []
    used = []
    for h in quoted:
        broker = adjusted(h, lambda o: o.broker_id)
        office = adjusted(h, lambda o: office_of.get(o.producer_id))
        if broker is None or office is None:
            continue
        days = (h.effective_date - h.received_on).days
        band = _band(days)
        bands = [1.0 if band == i else 0.0 for i in range(len(DAY_BANDS)) if i != REFERENCE_BAND]
        rows.append(
            [
                1.0,
                _clamp((broker[0] - broker[1]) * 100, -20, 20),
                _clamp((office[0] - office[1]) * 100, -20, 20),
                *bands,
                1.0 if getattr(h, "is_renewal", False) else 0.0,
                _clamp(len(h.lines), 1, 4) - 1,
                1.0 if kind_of.get(h.broker_id) == "wholesaler" else 0.0,
            ]
        )
        y.append(1.0 if h.ending == "bound" else 0.0)
        used.append(h)
    if not rows:
        raise SystemExit("No quoted outcomes with an earlier record to fit on")
    beta = fit(rows, y)
    quoted_days: list[date] = [h.quoted_on for h in used if h.quoted_on is not None]
    band_coefficients = iter(beta[3 : 3 + len(DAY_BANDS) - 1])
    renewal, lines, wholesaler = beta[3 + len(DAY_BANDS) - 1 :]
    return {
        "format": 1,
        "kind": "fitted",
        "name": "Fitted on the synthetic closed history",
        "description": (
            "SYNTHETIC. Fitted at home by evals/uw_evals/fit_bind_model.py on the generator's "
            "closed history, only to prove that a fitted model loads, is approved and scores. "
            "The synthetic history binds its quotes at random, so the coefficients say nothing "
            "about any real book. No premium, rate or price is read or produced."
        ),
        "target": {"event": "bound", "among": "quoted"},
        "fitted_on": {
            "synthetic": True,
            "outcomes": len(y),
            "bound": int(sum(y)),
            "from": min(quoted_days).isoformat(),
            "to": max(quoted_days).isoformat(),
            "source": f"uw_synth {data.generator_version} closed history, seed {data.seed}, "
            f"as of {data.as_of.isoformat()}",
            "method": "Logistic regression by IRLS with a small ridge, pure Python.",
        },
        "hit_ratio": {"window_months": WINDOW_MONTHS, "k": K},
        "intercept": r4(beta[0]),
        "inputs": [
            {
                "name": "broker_hit_ratio_vs_book",
                "encoding": "linear",
                "clamp": [-20, 20],
                "coefficient": r4(beta[1]),
            },
            {
                "name": "office_hit_ratio_vs_book",
                "encoding": "linear",
                "clamp": [-20, 20],
                "coefficient": r4(beta[2]),
            },
            {
                "name": "days_to_effective_date",
                "encoding": "bands",
                "bands": [
                    {
                        "from": low,
                        "below": high,
                        "coefficient": 0 if i == REFERENCE_BAND else r4(next(band_coefficients)),
                    }
                    for i, (low, high) in enumerate(DAY_BANDS)
                ],
            },
            {
                "name": "is_renewal",
                "encoding": "categorical",
                "reference": "no",
                "levels": {"yes": r4(renewal)},
            },
            {
                "name": "line_count",
                "encoding": "linear",
                "clamp": [1, 4],
                "center": 1,
                "coefficient": r4(lines),
            },
            {
                "name": "broker_kind",
                "encoding": "categorical",
                "reference": "retailer",
                "levels": {"wholesaler": r4(wholesaler)},
            },
        ],
    }


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, help="Write the model file here (else print it)")
    parser.add_argument("--seed", type=int, default=None)
    args = parser.parse_args(argv)
    text = json.dumps(build(seed=args.seed), indent=2) + "\n"
    if args.out:
        args.out.write_text(text)
        print(f"Wrote {args.out}")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
