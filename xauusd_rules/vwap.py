"""Does gold come back to its VWAP during the day?

THE RULE (written before any result was looked at, and not changed after)
  Day     6 p.m. New York, when gold opens again, to the 5 p.m. break the next day. One-minute bars. A day
          with fewer than 1,320 of its 1,380 bars, or with its first bar after 6:15 p.m., is left out.
  VWAP    The running sum of (high + low + close) / 3 x tick volume, divided by the running sum of tick
          volume, from 6 p.m. on.
  Away    The first one-minute close at least X dollars from the VWAP, an hour or more after the first bar.
          One event a day for each X.
  Back    A later minute, before the break, that trades through the VWAP as it stood a minute earlier or
          closes on its other side.

CHANCE
  Each day is rebuilt 1,000 times from its own minutes. Every minute keeps its size, its wicks, its tick volume
  and its place in the day. Only its direction is flipped, at random, half the time. The copies are as busy
  and as wild as the real day, but nothing pulls them toward the line or pushes them away.
  Copy 1 of every day makes one chance run, copy 2 the next, and so on. The same rule runs on each, and the
  real days are compared with these 1,000 runs.
  (The first version took the average of each day's copies and drew whole weeks again to get the doubt. On
  random walks that raised far too many false alarms, so it was replaced. See examples/false_alarms.py.)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .bars import gold_days
from .chance import against_runs
from .intraday import COPIES, days

TIMEFRAME = "M1"
QUESTION = "Does gold come back to its VWAP before the 5 p.m. New York break?"
DISTANCES = (5, 10, 20, 40)     # dollars an ounce
WARMUP = 60                     # minutes
SEED = 20261215


def vwap_line(h: np.ndarray, l: np.ndarray, c: np.ndarray, volume: np.ndarray) -> np.ndarray:
    typical = (h + l + c) / 3.0
    return np.cumsum(typical * volume, axis=1) / np.maximum(np.cumsum(volume), 1e-12)


def first_trip(line: np.ndarray, h: np.ndarray, l: np.ndarray, c: np.ndarray, minute: np.ndarray, distance: float):
    """For every copy (row): did price get this far from the line, did it come back, after how many minutes."""
    rows, gap = np.arange(len(c)), c - line
    far = (np.abs(gap) >= distance) & (minute >= WARMUP)
    away = far.any(axis=1)
    at = np.where(away, far.argmax(axis=1), 0)
    side = np.sign(gap[rows, at])
    line_before = np.concatenate([np.full((len(c), 1), np.nan), line[:, :-1]], axis=1)
    touched = (l <= line_before) & (h >= line_before)
    crossed = side[:, None] * gap <= 0
    later = np.arange(c.shape[1]) > at[:, None]
    home = (touched | crossed) & later & away[:, None]
    back = home.any(axis=1)
    minutes = np.where(back, minute[home.argmax(axis=1)] - minute[at], np.nan)
    return away, back, minutes


def run(bars: pd.DataFrame, distances=DISTANCES, copies: int = COPIES, seed: int = SEED) -> dict:
    """bars: one-minute bars on the UTC clock with tick_volume."""
    if "tick_volume" not in bars:
        raise ValueError("The VWAP rule needs a tick_volume column.")
    # per distance, for the real days (place 0) and every chance run: days away, days back, minutes it took
    away_days = {x: np.zeros(copies + 1) for x in distances}
    back_days = {x: np.zeros(copies + 1) for x in distances}
    took = {x: ([], []) for x in distances}
    used = []
    for day in days(bars, copies, seed):
        used.append(day.date)
        line = vwap_line(day.high, day.low, day.close, day.volume)
        for x in distances:
            away, back, minutes = first_trip(line, day.high, day.low, day.close, day.minute, x)
            away_days[x] += away
            back_days[x] += back
            took[x][0].append(minutes[:1][back[:1]])
            took[x][1].append(minutes[1:][back[1:]])
    label, keep = gold_days(bars)
    rows = []
    for x in distances:
        a, b = away_days[x], back_days[x]
        rows.append(against_runs("$%g away" % x, len(used), 100 * a[0] / len(used), 100 * a[1:] / len(used)))
        if a[0] and a[1:].all():
            r = against_runs("$%g away, came back" % x, a[0], 100 * b[0] / a[0], 100 * b[1:] / a[1:])
            for key, minutes in zip(("median_minutes", "median_minutes_chance"), took[x]):
                minutes = np.concatenate(minutes)
                r[key] = float(np.median(minutes)) if len(minutes) else None
            rows.append(r)
    return {"rule": "vwap", "question": QUESTION,
            "sample": {"days": len(used), "left_out": int(label[keep].nunique()) - len(used),
                       "first": str(used[0].date()), "last": str(used[-1].date())},
            "settings": {"copies": copies, "seed": seed}, "rows": rows}
