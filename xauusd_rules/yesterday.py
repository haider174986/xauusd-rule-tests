"""Does gold go the other way the day after a move?

THE RULE
  Direction  A day is up if it closed above the close of the trading day before, down if below.
  Reversal   The day goes the other way from the day before. Days without a change are left out.
  Big day    The day before moved at least twice as much as an ordinary day: the median move of the 20
             trading days before it.
  Betting    "Against yesterday" takes the opposite of yesterday's direction at yesterday's close and holds
             one day. In percent, before the spread and the overnight cost.
  Weekdays only. The short Sunday bar that some brokers add is left out, so Monday runs from Friday's close.

CHANCE
  The days keep their own moves, and only which day comes after which is shuffled, 10,000 times. The chance
  figure is not exactly 50%: gold has more up days than down days, which makes a reversal a little rarer.
  Up days and down days are not tested apart: with the same days shuffled, one count fixes the other.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .bars import check_size, weekdays
from .chance import against_runs

TIMEFRAME = "D1"
QUESTION = "Does gold reverse the direction of the day before?"
ORDINARY = 20                   # days that set the size of an ordinary move
BIG = 2.0
SHUFFLES = 10_000
SEED = 20261110
_BATCH = 500


def pairs(days: pd.DataFrame) -> pd.DataFrame:
    """One row per pair of trading days in a row: what yesterday did and what today did."""
    change = weekdays(days)["close"].pct_change().iloc[1:] * 100.0
    ordinary = change.abs().rolling(ORDINARY).median().shift(1)
    p = pd.DataFrame({"yesterday": np.sign(change).shift(1), "size": (change.abs() / ordinary).shift(1),
                      "change": change})
    p = p[p["size"].notna() & (p["yesterday"] != 0) & (p["change"] != 0)].copy()
    p["reversed"] = np.sign(p["change"]) != p["yesterday"]
    return p


def run(days: pd.DataFrame, shuffles: int = SHUFFLES, seed: int = SEED) -> dict:
    """days: daily bars."""
    check_size(days, TIMEFRAME)
    p = pairs(days)
    if len(p) < 30:
        raise ValueError("Too few daily bars: %d usable pairs of days." % len(p))
    rng = np.random.default_rng(seed)
    y, change = p["yesterday"].to_numpy(), p["change"].to_numpy()
    groups = {"every day": np.ones(len(p), dtype=bool), "after a big day": p["size"].to_numpy() >= BIG}
    runs, bet = {k: [] for k in groups}, []
    for _ in range(max(1, shuffles // _BATCH)):
        other = change[np.argsort(rng.random((_BATCH, len(p))), axis=1)]
        turned = np.sign(other) != y
        for k, g in groups.items():
            runs[k].append(100.0 * turned[:, g].mean(axis=1))
        bet.append((-y * other).mean(axis=1))
    rows = [against_runs(k, g.sum(), 100.0 * p["reversed"].to_numpy()[g].mean(), np.concatenate(runs[k]))
            for k, g in groups.items() if g.sum() > 1]
    rows.append(against_runs("average result of betting against yesterday", len(p), (-y * change).mean(),
                             np.concatenate(bet), digits=3))
    return {"rule": "yesterday", "question": QUESTION,
            "sample": {"pairs of days": len(p), "first": str(p.index[0].date()), "last": str(p.index[-1].date())},
            "settings": {"shuffles": shuffles, "seed": seed}, "rows": rows}
