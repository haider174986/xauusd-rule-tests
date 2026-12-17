"""Does gold come back to its VWAP during the day?

THE RULE (written before any result was looked at, and not changed after)
  Day     6 p.m. New York, when gold opens again, to the 5 p.m. break the next day. One-minute bars. A day
          with fewer than 1,320 of its 1,380 bars is left out.
  VWAP    The running sum of (high + low + close) / 3 x tick volume, divided by the running sum of tick
          volume, from 6 p.m. on.
  Away    The first one-minute close at least X dollars from the VWAP, an hour or more after the open.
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

from .bars import gold_days, reopen
from .chance import against_runs

TIMEFRAME = "M1"
QUESTION = "Does gold come back to its VWAP before the 5 p.m. New York break?"
DISTANCES = (5, 10, 20, 40)     # dollars an ounce
WARMUP = 60                     # minutes
MIN_BARS = 1320
LATEST_START = 15               # minutes after 6 p.m. by which the first bar must be there
COPIES = 1000
SEED = 20261215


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
    label, keep = gold_days(bars)
    bars, label = bars[keep], label[keep]
    rng = np.random.default_rng(seed)
    # per distance, for the real days (place 0) and every chance run: days away, days back, minutes it took
    away_days = {x: np.zeros(copies + 1) for x in distances}
    back_days = {x: np.zeros(copies + 1) for x in distances}
    took = {x: ([], []) for x in distances}
    used, left_out = [], 0
    for day, d in bars.groupby(label):
        late = (d.index[0] - reopen(day)) / pd.Timedelta(minutes=1)
        if len(d) < MIN_BARS or late > LATEST_START:
            left_out += 1
            continue
        used.append(day)
        signs = rng.integers(0, 2, size=(copies, len(d))).astype(np.int8) * 2 - 1
        signs = np.vstack([np.ones((1, len(d)), dtype=np.int8), signs])
        h, l, c = copies_of_day(d["open"].iloc[0], d["high"].to_numpy(), d["low"].to_numpy(),
                                d["close"].to_numpy(), signs)
        line = vwap_line(h, l, c, d["tick_volume"].to_numpy())
        minute = np.asarray((d.index - d.index[0]) / pd.Timedelta(minutes=1))
        for x in distances:
            away, back, minutes = first_trip(line, h, l, c, minute, x)
            away_days[x] += away
            back_days[x] += back
            took[x][0].append(minutes[:1][back[:1]])
            took[x][1].append(minutes[1:][back[1:]])
    if not used:
        raise ValueError("No complete gold day in these bars. One-minute bars are needed, from 6 p.m. to 5 p.m. "
                         "New York time.")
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
            "sample": {"days": len(used), "left_out": left_out, "first": str(used[0].date()),
                       "last": str(used[-1].date())},
            "settings": {"copies": copies, "seed": seed}, "rows": rows}
