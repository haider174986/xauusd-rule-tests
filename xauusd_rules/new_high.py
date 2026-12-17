"""Does a new 20-day high carry on?

THE RULE
  New high     The day's high is above the highest high of the 20 trading days before it: the price at which a
               buy-stop on a 20-day channel fills.
  Fell back    The day closed at or under the old high.
  What next    The change from that day's close to the close 5 and 20 trading days later, in percent, before
               the spread and the overnight cost.
  A short Sunday evening bar is made part of Monday.

CHANCE, for the day of the break
  Every day is cut into its gap, its body and its wicks, the days are put in a random order and the price path
  is built again, 10,000 times. Same moves, same total rise, only the order is luck.
  How many new highs there are is printed but not tested. That count also depends on how the wild and the quiet
  days follow each other, and a random order breaks that up: on walks with nothing in them it raised a false
  alarm about one time in four. The share that closed back under does not have this problem.

CHANCE, for what comes next
  Gold rose in most years, so any day is followed by a rise on average. The new-high days are therefore slid
  to another place inside their own year, 10,000 times: each year keeps its number of events and their spacing.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from .bars import check_size, weekdays
from .chance import against_runs

TIMEFRAME = "D1"
QUESTION = "Does gold carry on after a new 20-day high?"
LOOKBACK = 20
SETTLE = 20                     # days skipped at the start on top of the lookback
AHEAD = (5, 20)                 # trading days
RUNS = 10_000
SEED = 20261124
_BATCH = 500


def breaks(high: np.ndarray, lookback: int = LOOKBACK) -> tuple[np.ndarray, np.ndarray]:
    """Which days make a new high, and the old high they had to beat. high: days, or paths x days."""
    h = np.atleast_2d(high)
    old = np.full(h.shape, np.nan)
    old[:, lookback:] = sliding_window_view(h, lookback, axis=1).max(axis=2)[:, :-1]
    made = h > old
    return (made[0], old[0]) if np.ndim(high) == 1 else (made, old)


def fell_back(high: np.ndarray, close: np.ndarray, counted: np.ndarray) -> np.ndarray:
    """For every path: the share of its new highs that closed back under the old one."""
    made, old = breaks(high)
    made, back = made[:, counted], close[:, counted] <= old[:, counted]
    return 100.0 * (made & back).sum(axis=1) / np.maximum(made.sum(axis=1), 1)


def shuffled(d: pd.DataFrame, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Highs and closes (as logs) of 500 paths made of the same days in another order."""
    o, h, c = (np.log(d[k].to_numpy()) for k in ("open", "high", "close"))
    gap, body, wick = o[1:] - c[:-1], c[1:] - o[1:], h[1:] - o[1:]
    order = np.argsort(rng.random((_BATCH, len(gap))), axis=1)
    close = c[0] + np.cumsum(gap[order] + body[order], axis=1)
    high = close - body[order] + wick[order]
    first = np.ones((_BATCH, 1))
    return np.concatenate([first * h[0], high], axis=1), np.concatenate([first * c[0], close], axis=1)


def run(days: pd.DataFrame, runs: int = RUNS, seed: int = SEED) -> dict:
    """days: daily bars."""
    check_size(days, TIMEFRAME)
    d = weekdays(days, sunday="join")
    counted = np.arange(LOOKBACK + SETTLE, len(d) - max(AHEAD))
    if len(counted) < 100:
        raise ValueError("Too few daily bars: %d. A year or more is needed." % len(d))
    rng = np.random.default_rng(seed)
    made = breaks(d["high"].to_numpy())[0]
    n = int(made[counted].sum())
    if not n:
        raise ValueError("No new 20-day high in these bars.")
    real = fell_back(np.log(d["high"].to_numpy())[None, :], np.log(d["close"].to_numpy())[None, :], counted)
    walks = np.concatenate([fell_back(*shuffled(d, rng), counted) for _ in range(max(1, runs // _BATCH))])
    rows = [against_runs("new 20-day high, closed back under the old one", n, real[0], walks)]

    year = d.index.year.to_numpy()
    by_year = [counted[year[counted] == y] for y in sorted(set(year[counted].tolist()))]
    slide = [rng.integers(0, len(days_of), runs) for days_of in by_year]
    price = d["close"].to_numpy()
    for ahead in AHEAD:
        change = np.full(len(price), np.nan)
        change[:-ahead] = 100.0 * (price[ahead:] / price[:-ahead] - 1.0)
        total = np.zeros(runs)
        for days_of, by in zip(by_year, slide):
            events = np.flatnonzero(made[days_of])
            if len(events):
                m = len(days_of)
                moved = days_of[(events[None, :] + np.arange(m)[:, None]) % m]
                total += change[moved].sum(axis=1)[by]
        rows.append(against_runs("%d days after a new 20-day high" % ahead, n,
                                 change[counted[made[counted]]].mean(), total / n, digits=2))
    return {"rule": "new-high", "question": QUESTION,
            "sample": {"days": len(counted), "new_highs": n, "first": str(d.index[counted[0]].date()),
                       "last": str(d.index[counted[-1]].date())},
            "settings": {"runs": runs, "seed": seed}, "rows": rows}
