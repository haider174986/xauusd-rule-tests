"""How far does gold pull back after a big hour?

THE RULE
  Hour      A clock hour built from its twelve five-minute bars, all twelve present.
  Move      Close minus open of that hour. A "$20 hour" moved $20 or more, up or down.
  After     The very next clock hour, also complete. The hour before the daily break therefore never counts.
  Pullback  How far price goes against the move in the next hour, measured from the big hour's close. Gave
            back half: the pullback is at least half of the move.
  Followed  The next hour's close minus the big hour's close, in the direction of the move. This is what
            "jump in after a big hour" earns in dollars an ounce before the spread.

CHANCE
  A big hour is followed by big swings both ways, and that alone looks like a pullback. So every big hour keeps
  its size and the hour that really followed it, and only its direction is replaced by a coin flip, 10,000
  times. If the direction of a big hour said nothing about the next one, the real figures would sit among
  these. (Another control, swapping which hour follows which, was tried first and dropped: it also breaks the
  link between the size of a move and the size of the swings after it.)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .bars import five_minutes
from .chance import against_runs

TIMEFRAME = "M5"
QUESTION = "Does gold give a big hour back in the next hour, or carry on?"
MOVES = (10, 20, 30)            # dollars an ounce
FLIPS = 10_000
SEED = 20261123
_BATCH = 500


def hours(bars: pd.DataFrame) -> pd.DataFrame:
    """Complete clock hours from five-minute bars (one-minute bars are joined first)."""
    b = five_minutes(bars)
    g = b.groupby(b.index.floor("h"))
    h = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(),
                      "close": g["close"].last(), "bars": g.size()})
    h["spread"] = g["spread"].median() if "spread" in b else np.nan
    return h[h["bars"] == 12]


def after(h: pd.DataFrame) -> pd.DataFrame:
    """Every complete hour whose next clock hour is complete too, with what happened in that next hour."""
    nxt = h.reindex(h.index + pd.Timedelta(hours=1))
    t = pd.DataFrame({
        "move": h["close"].to_numpy() - h["open"].to_numpy(),
        "fell": np.maximum(h["close"].to_numpy() - nxt["low"].to_numpy(), 0.0),
        "rose": np.maximum(nxt["high"].to_numpy() - h["close"].to_numpy(), 0.0),
        "result": nxt["close"].to_numpy() - h["close"].to_numpy(),
        "spread": h["spread"].to_numpy(),
    }, index=h.index)
    return t[nxt["close"].notna().to_numpy() & (t["move"] != 0).to_numpy()]


def figures(direction: np.ndarray, t: pd.DataFrame) -> dict:
    """direction: one row of +1 and -1 for the real hours, or many rows for the coin flips."""
    size = t["move"].abs().to_numpy()
    against = np.where(direction > 0, t["fell"].to_numpy(), t["rose"].to_numpy())
    result = direction * t["result"].to_numpy()
    return {"half": 100.0 * (against >= 0.5 * size).mean(axis=1), "on": 100.0 * (result > 0).mean(axis=1),
            "mean": result.mean(axis=1)}


def run(bars: pd.DataFrame, moves=MOVES, flips: int = FLIPS, seed: int = SEED) -> dict:
    """bars: five-minute or one-minute bars. The clock does not matter here, only whole hours."""
    rng = np.random.default_rng(seed)
    table = after(hours(bars))
    if not len(table):
        raise ValueError("No two complete hours in a row in these bars.")
    rows = []
    for x in moves:
        t = table[table["move"].abs() >= x]
        if len(t) < 2:
            continue
        real = figures(np.sign(t["move"].to_numpy())[None, :], t)
        coin = [figures(np.where(rng.random((_BATCH, len(t))) < 0.5, 1, -1), t) for _ in range(max(1, flips // _BATCH))]
        runs = {k: np.concatenate([c[k] for c in coin]) for k in real}
        rows.append(against_runs("$%g hour, gave back half or more" % x, len(t), real["half"][0], runs["half"]))
        rows.append(against_runs("$%g hour, carried on" % x, len(t), real["on"][0], runs["on"]))
        r = against_runs("$%g hour, average result of following it" % x, len(t), real["mean"][0], runs["mean"], "$", 2)
        if t["spread"].notna().any():
            r["median_spread"] = round(float(t["spread"].median()), 2)
        rows.append(r)
    if not rows:
        raise ValueError("Fewer than two hours moved $%g or more in these bars." % min(moves))
    return {"rule": "big-hour", "question": QUESTION,
            "sample": {"hours": len(table), "first": str(table.index[0].date()), "last": str(table.index[-1].date())},
            "settings": {"flips": flips, "seed": seed}, "rows": rows}
