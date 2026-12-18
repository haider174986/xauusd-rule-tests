"""Load gold bars, put them on the UTC clock and cut them into gold days.

A table of bars has a UTC time index and the columns open, high, low and close. The VWAP rule also needs
tick_volume. spread is optional and is a price: 0.20 means 20 cents an ounce.
"""
from __future__ import annotations

import re
import time
from collections import Counter
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

NEW_YORK = ZoneInfo("America/New_York")
PRICES = ["open", "high", "low", "close"]
FITS = {"M1": [1], "M5": [1, 5], "D1": [1440]}      # minutes between the bars a rule can work with


def _tidy(bars: pd.DataFrame) -> pd.DataFrame:
    bars = bars[bars.index.notna()].sort_index()
    return bars[~bars.index.duplicated(keep="first")]


def read_csv(path, point: float | None = None) -> pd.DataFrame:
    """Read a MetaTrader 5 export (<DATE> <TIME> <OPEN> ...) or a plain file with the columns
    time, open, high, low, close, tick_volume, spread.

    MetaTrader writes the spread in points. Whole numbers are therefore multiplied by the size of one
    point, which is read from the number of decimals in the prices unless you give it."""
    with open(path, "rb") as fh:
        encoding = "utf-16" if fh.read(2) in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    with open(path, encoding=encoding) as fh:
        head = next((line for line in fh if line.strip()), "")
    sep = max("\t;,", key=head.count)
    text = pd.read_csv(path, sep=sep, dtype=str, encoding=encoding)
    text.columns = [c.strip().strip("<>").lower() for c in text.columns]
    text = text.rename(columns={"tickvol": "tick_volume", "datetime": "time"})
    if "date" in text:
        stamp = text["date"] + " " + text["time"] if "time" in text else text["date"]
    elif "time" in text:
        stamp = text["time"]
    else:
        raise ValueError("%s has no time column" % path)
    missing = [c for c in PRICES if c not in text]
    if missing:
        raise ValueError("%s has no column: %s" % (path, ", ".join(missing)))
    stamp = stamp.str.replace(r"^(\d{4})\.(\d{2})\.(\d{2})", r"\1-\2-\3", regex=True)
    when = pd.DatetimeIndex(pd.to_datetime(stamp, utc=True)).tz_localize(None)
    keep = [c for c in PRICES + ["tick_volume", "spread"] if c in text]
    if sep != ",":                          # 4000,25 in a file made for a German or French Excel
        text[keep] = text[keep].apply(lambda column: column.str.replace(",", ".", regex=False))
    out = pd.DataFrame({c: pd.to_numeric(text[c]).to_numpy(dtype=float) for c in keep}, index=when)
    bad = ~(out[PRICES] > 0).all(axis=1).to_numpy()
    if bad.any():
        n = int(bad.sum())
        raise ValueError("%s has %d row%s with a price that is missing or not above zero, the first at %s. "
                         "Remove them and try again." % (path, n, "s" * (n != 1), out.index[bad][0]))
    if "spread" in out and (out["spread"] % 1 == 0).all():
        if point is None:
            point = 10.0 ** -int(text["close"].str.partition(".")[2].str.len().max())
        out["spread"] *= point
    return _tidy(out)


def read_mt5(symbol: str, timeframe: str, start: str, end: str, path: str | None = None) -> pd.DataFrame:
    """Read bars from the MetaTrader 5 that is open on this PC (Windows). Only reads: it places no order.
    The bars carry the broker's server clock, see to_utc()."""
    import MetaTrader5 as mt5

    if not (mt5.initialize(path) if path else mt5.initialize()):
        raise SystemExit("MetaTrader 5 did not answer: %s. Open it and log in first." % (mt5.last_error(),))
    try:
        info = mt5.symbol_info(symbol)
        if info is None:
            raise SystemExit("This account has no symbol called %s. Copy the exact name from Market Watch "
                             "(an Exness Standard account has XAUUSDm)." % symbol)
        if not info.visible:
            mt5.symbol_select(symbol, True)
        frame = getattr(mt5, "TIMEFRAME_" + timeframe)
        step = pd.Timedelta(days={"M1": 10, "M5": 40}.get(timeframe, 4000))
        at, last, parts = pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC"), []
        while at < last:
            until = min(at + step, last)
            for _ in range(8):      # the first request makes the terminal download the history
                got = mt5.copy_rates_range(symbol, frame, int(at.timestamp()), int(until.timestamp()))
                if got is not None and len(got):
                    parts.append(pd.DataFrame(got))
                    break
                time.sleep(1)
            at = until
        if not parts:
            raise SystemExit("No %s bars of %s between %s and %s." % (timeframe, symbol, start, end))
        b = pd.concat(parts)
        b.index = pd.to_datetime(b["time"], unit="s")
        b["spread"] = b["spread"] * info.point
        return _tidy(b[PRICES + ["tick_volume", "spread"]].astype(float))
    finally:
        mt5.shutdown()


def check_size(bars: pd.DataFrame, timeframe: str) -> None:
    """Refuse bars of another size: a rule for daily bars gives nonsense on five-minute bars."""
    step = pd.Series(bars.index).diff().median() / pd.Timedelta(minutes=1)
    if step not in FITS[timeframe]:
        raise ValueError("This rule needs %s bars, but the bars given are %g minutes apart." % (timeframe, step))


def server_clock(bars: pd.DataFrame) -> tuple[str, int]:
    """Find out which clock the broker stamps its bars with, from gold's daily break.

    Gold stops at 5 p.m. New York time and opens again at 6 p.m. A server on UTC therefore shows the first
    bar at 22:00 while New York is on summer time and at 23:00 in winter. A server that follows New York
    plus 7 hours shows it at 01:00 all year."""
    t = bars.index
    wait = np.diff(t.values) / np.timedelta64(1, "m")
    first = {True: Counter(), False: Counter()}
    for r in t[1:][(wait > max(30, 1.5 * np.median(wait))) & (wait < 360)]:
        noon = pd.Timestamp(r.date()) + pd.Timedelta(hours=12)
        first[bool(noon.tz_localize(NEW_YORK).dst())][r.hour] += 1
    hour = {summer: c.most_common(1)[0][0] for summer, c in first.items() if c}
    if not hour:
        raise ValueError("These bars have no daily break, so the broker's clock cannot be read from them. "
                         "Give it by hand: utc, utc+3 or new-york+7.")
    if len(hour) == 2 and hour[True] == hour[False]:
        return "new-york", (hour[True] - 18) % 24
    if len(hour) == 2 and (hour[False] - hour[True]) % 24 != 1:
        raise ValueError("The daily break sits at %d:00 in summer and %d:00 in winter, which fits no clock "
                         "known here. Give it by hand: utc, utc+3 or new-york+7." % (hour[True], hour[False]))
    ahead = (hour[True] - 22 if True in hour else hour[False] - 23) % 24
    return "utc", ahead if ahead <= 14 else ahead - 24


def to_utc(bars: pd.DataFrame, clock: str = "auto") -> pd.DataFrame:
    """Move bars from the broker's clock to UTC. clock: auto, utc, utc+3, new-york+7 and the like."""
    if clock == "auto":
        kind, ahead = server_clock(bars)
    else:
        m = re.fullmatch(r"(utc|new-york)([+-]\d{1,2})?", clock.strip().lower())
        if not m:
            raise ValueError("Unknown clock %r: use auto, utc, utc+3 or new-york+7." % clock)
        kind, ahead = m.group(1), int(m.group(2) or 0)
    out = bars.copy()
    out.index = bars.index - pd.Timedelta(hours=ahead)
    if kind == "new-york":
        out.index = (out.index.tz_localize(NEW_YORK, ambiguous="NaT", nonexistent="NaT")
                     .tz_convert("UTC").tz_localize(None))
    return _tidy(out)


def gold_days(bars: pd.DataFrame) -> tuple[pd.DatetimeIndex, np.ndarray]:
    """The gold day of every bar (6 p.m. New York the evening before to 5 p.m.), and which bars to keep:
    not the ones inside the daily break, and not a weekend."""
    ny = bars.index.tz_localize("UTC").tz_convert(NEW_YORK)
    evening = np.asarray(ny.hour >= 18).astype(int)
    day = ny.tz_localize(None).normalize() + pd.to_timedelta(evening, unit="D")
    return day, np.asarray((ny.hour != 17) & (day.day_of_week < 5))


def reopen(day: pd.Timestamp) -> pd.Timestamp:
    """6 p.m. New York on the evening before, in UTC."""
    return (day - pd.Timedelta(hours=6)).tz_localize(NEW_YORK).tz_convert("UTC").tz_localize(None)


def five_minutes(bars: pd.DataFrame) -> pd.DataFrame:
    """Build five-minute bars from one-minute bars. Five-minute bars come back unchanged."""
    if len(bars) > 1 and pd.Series(bars.index).diff().mode()[0] >= pd.Timedelta(minutes=5):
        return bars
    g = bars.groupby(bars.index.floor("5min"))
    out = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(),
                        "close": g["close"].last()})
    if "spread" in bars:
        out["spread"] = g["spread"].median()
    return out


def weekdays(days: pd.DataFrame, sunday: str = "drop") -> pd.DataFrame:
    """Daily bars from Monday to Friday. Some brokers add a short bar for Sunday evening: leave it out
    ("drop") or make it part of Monday ("join")."""
    d = days[days.index.day_of_week < 5].copy()
    if sunday == "join":
        for t, s in days[days.index.day_of_week == 6].iterrows():
            at = d.index.searchsorted(t)
            if at < len(d) and (d.index[at] - t).days <= 2:
                monday = d.index[at]
                d.loc[monday, "open"] = s["open"]
                d.loc[monday, "high"] = max(d.loc[monday, "high"], s["high"])
                d.loc[monday, "low"] = min(d.loc[monday, "low"], s["low"])
    return d
