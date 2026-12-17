"""Test an intraday rule of your own against chance.

THE RULE
  A function that looks at one gold day (6 p.m. New York to the 5 p.m. break, one-minute bars) and returns two
  things: did the rule apply, and what came of it. What came of it is true or false, or a result in dollars.

CHANCE
  Each day is rebuilt 1,000 times from its own minutes. Every minute keeps its size, its wicks, its tick volume
  and its place in the day. Only its direction is flipped, at random, half the time.
  Copy 1 of every day makes one chance run, copy 2 the next, and so on. The same function runs on each.
  These copies have no trend. A rule that only buys will therefore beat them in a year in which gold rose,
  because gold rose and not because the rule is good.
"""
from __future__ import annotations

from typing import Callable, Iterator, NamedTuple

import numpy as np
import pandas as pd

from .bars import gold_days, reopen
from .chance import against_runs

MIN_BARS = 1320                 # of the 1,380 minutes from 6 p.m. to 5 p.m. New York
LATEST_START = 15               # minutes after 6 p.m. by which the first bar must be there
COPIES = 1000


class Day(NamedTuple):
    """One gold day. high, low and close have a row for the real day (the first) and one for every copy,
    and a column for every minute."""
    date: pd.Timestamp
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray          # tick volume of every minute, the same for all rows
    minute: np.ndarray          # minutes since the first bar of the day


def copies_of_day(start: float, high: np.ndarray, low: np.ndarray, close: np.ndarray, signs: np.ndarray):
    """Rebuild a day once for each row of signs: +1 keeps the direction of a minute, -1 turns it upside
    down, wicks included. Returns the highs, lows and closes of every copy."""
    before = np.concatenate([[start], close[:-1]])
    up, down, move = high - before, before - low, close - before
    c = start + np.cumsum(signs * move, axis=1)
    prev = np.concatenate([np.full((len(signs), 1), start), c[:, :-1]], axis=1)
    h = prev + np.where(signs > 0, up, down)
    l = prev - np.where(signs > 0, down, up)
    return h, l, c


def days(bars: pd.DataFrame, copies: int = COPIES, seed: int = 1) -> Iterator[Day]:
    """Every complete gold day in one-minute bars on the UTC clock, with its copies."""
    rng = np.random.default_rng(seed)
    label, keep = gold_days(bars)
    found = False
    for date, d in bars[keep].groupby(label[keep]):
        late = (d.index[0] - reopen(date)) / pd.Timedelta(minutes=1)
        if len(d) < MIN_BARS or late > LATEST_START:
            continue
        found = True
        signs = rng.integers(0, 2, size=(copies, len(d))).astype(np.int8) * 2 - 1
        signs = np.vstack([np.ones((1, len(d)), dtype=np.int8), signs])
        h, l, c = copies_of_day(d["open"].iloc[0], d["high"].to_numpy(), d["low"].to_numpy(),
                                d["close"].to_numpy(), signs)
        volume = d["tick_volume"].to_numpy() if "tick_volume" in d else np.ones(len(d))
        yield Day(date, h, l, c, volume, np.asarray((d.index - d.index[0]) / pd.Timedelta(minutes=1)))
    if not found:
        raise ValueError("No complete gold day in these bars. One-minute bars are needed, from 6 p.m. to 5 p.m. "
                         "New York time.")


def run(bars: pd.DataFrame, rule: Callable[[Day], tuple], copies: int = COPIES, seed: int = 1) -> dict:
    """rule(day) returns two arrays with one value for every row of day.close: whether the rule applied, and
    what came of it (true or false, or dollars)."""
    count = total = np.zeros(copies + 1)
    dates = []
    for day in days(bars, copies, seed):
        applied, result = (np.asarray(x) for x in rule(day))
        count, total = count + applied, total + np.where(applied, result, 0)
        dates.append(day.date)
    if not count[0]:
        raise ValueError("The rule never applied to a complete gold day in these bars.")
    unit, size, digits = ("%", 100.0, 1) if result.dtype == bool else ("$", 1.0, 2)
    some = count[1:] > 0
    name = rule.__name__.replace("_", " ")
    return {"rule": "own", "question": (rule.__doc__ or name).strip().splitlines()[0],
            "sample": {"days": len(dates), "first": str(dates[0].date()), "last": str(dates[-1].date())},
            "settings": {"copies": copies, "seed": seed},
            "rows": [against_runs(name, count[0], size * total[0] / count[0],
                                  size * total[1:][some] / count[1:][some], unit, digits)]}
