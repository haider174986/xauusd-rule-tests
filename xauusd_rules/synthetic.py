"""Made-up gold bars, where the right answer is known.

With the default settings there is nothing to find: every move is a coin flip. Each planted effect is one
number, so you can see how large an effect has to be before a test finds it.

Real gold has quiet months and wild ones. swings adds them: 0 is none, 0.4 is about what gold has. They say
nothing about direction, so a sound test still finds nothing.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .bars import NEW_YORK, reopen

# typical size of a one-minute move in dollars, by New York hour: quiet nights, a busy morning
_SIZE = np.array([0.8] * 3 + [1.2] * 5 + [2.0] * 4 + [1.2] * 6 + [0.8] * 6)


def _wildness(n: int, seed: int, swings: float) -> np.ndarray:
    """One number a day, about 1 on average, that drifts slowly: today's is 97% of yesterday's plus something new."""
    if not swings:
        return np.ones(n)
    new = np.random.default_rng([seed, 1]).standard_normal(n)
    level = np.empty(n)
    level[0] = new[0]
    for i in range(1, n):
        level[i] = 0.97 * level[i - 1] + (1 - 0.97 ** 2) ** 0.5 * new[i]
    return np.exp(swings * level - swings ** 2 / 2)


def minutes(days: int = 60, seed: int = 1, pull: float = 0.0, snap: float = 0.0, price: float = 4000.0,
            start: str = "2026-01-05", swings: float = 0.0) -> pd.DataFrame:
    """One-minute bars on the UTC clock, with the daily break and without weekends.

    pull  share of the gap to the day's VWAP that price gives back every minute
    snap  share of a $20 hour that price gives back over the next hour"""
    rng = np.random.default_rng(seed)
    index, rows, last = [], [], price
    for day, wild in zip(pd.bdate_range(start, periods=days), _wildness(days, seed, swings)):
        t = reopen(day) + pd.to_timedelta(np.arange(1380), unit="min")
        index.append(t)
        size = wild * _SIZE[t.tz_localize("UTC").tz_convert(NEW_YORK).hour]
        step, wick = size * rng.standard_normal(1380), 0.4 * size[:, None] * np.abs(rng.standard_normal((1380, 2)))
        volume = np.round(100 * size * (0.5 + rng.random(1380)))
        money = shares = drift = 0.0
        hour_open = last
        for i in range(1380):
            if i and i % 60 == 0:
                body = last - hour_open
                drift = -snap * body / 60 if abs(body) >= 20 else 0.0
                hour_open = last
            line = money / shares if shares else last
            o, last = last, last + step[i] + drift - pull * (last - line)
            h, l = max(o, last) + wick[i, 0], min(o, last) - wick[i, 1]
            rows.append((o, h, l, last, volume[i], 0.24))
            money, shares = money + (h + l + last) / 3 * volume[i], shares + volume[i]
    return pd.DataFrame(rows, columns=["open", "high", "low", "close", "tick_volume", "spread"],
                        index=index[0].append(index[1:]))


def days(n: int = 1500, seed: int = 1, reverse: float = 0.5, follow: float = 0.0, price: float = 1300.0,
         start: str = "2014-01-02", swings: float = 0.0) -> pd.DataFrame:
    """Daily bars, Monday to Friday.

    reverse  how often a day goes the other way from the day before (0.5 is a coin flip)
    follow   percent a day that price drifts up on the five days after a new 20-day high"""
    rng = np.random.default_rng(seed)
    wild = _wildness(n, seed, swings)
    size, coin = wild * (0.05 + 0.7 * np.abs(rng.standard_normal(n))), rng.random(n)
    wick = 0.0025 * wild[:, None] * np.abs(rng.standard_normal((n, 2)))
    bars = np.empty((n, 4))
    last, way, push = price, 1, 0
    for i in range(n):
        way = -way if coin[i] < reverse else way
        o, last = last, last * (1 + (way * size[i] + (follow if push > 0 else 0.0)) / 100)
        bars[i] = o, max(o, last) * (1 + wick[i, 0]), min(o, last) * (1 - wick[i, 1]), last
        push = 5 if i >= 20 and bars[i, 1] > bars[i - 20:i, 1].max() else push - 1
    return pd.DataFrame(bars, columns=["open", "high", "low", "close"], index=pd.bdate_range(start, periods=n))
