"""python -m unittest

The important question about a test like this: does it stay quiet when there is nothing to find, and does
it speak up when there is? Both are checked here on made-up bars, where the right answer is known.
"""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

from xauusd_rules import bars, big_hour, chance, intraday, new_high, synthetic, vwap, yesterday
from xauusd_rules.__main__ import demo, main, table

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPECTED = os.path.join(ROOT, "examples", "synthetic", "expected.json")


def row(result, name):
    found = [r for r in result["rows"] if r["name"] == name]
    assert len(found) == 1, "%s not in %s" % (name, [r["name"] for r in result["rows"]])
    return found[0]


class Clock(unittest.TestCase):
    """Every rule needs to know when New York closes, whatever clock the broker uses."""

    @classmethod
    def setUpClass(cls):
        # February to April 2026: the US changed its clocks on 8 March
        cls.utc = synthetic.minutes(days=50, seed=3, start="2026-02-16")

    def shifted(self, how):
        b = self.utc.copy()
        b.index = how(b.index)
        return b

    def test_utc_server(self):
        self.assertEqual(bars.server_clock(self.utc), ("utc", 0))
        self.assertTrue(bars.to_utc(self.utc).index.equals(self.utc.index))

    def test_new_york_plus_seven_server(self):
        b = self.shifted(lambda t: t.tz_localize("UTC").tz_convert("America/New_York").tz_localize(None)
                         + pd.Timedelta(hours=7))
        self.assertEqual(bars.server_clock(b), ("new-york", 7))
        self.assertTrue((bars.to_utc(b).index == self.utc.index).all())

    def test_fixed_offset_server(self):
        b = self.shifted(lambda t: t + pd.Timedelta(hours=3))
        self.assertEqual(bars.server_clock(b), ("utc", 3))
        self.assertTrue((bars.to_utc(b).index == self.utc.index).all())

    def test_one_season_is_enough(self):
        b = self.shifted(lambda t: t + pd.Timedelta(hours=2))
        b = b[b.index < "2026-03-01"]
        self.assertTrue((bars.to_utc(b).index == self.utc.index[:len(b)]).all())

    def test_clock_by_hand(self):
        b = self.shifted(lambda t: t - pd.Timedelta(hours=5))
        self.assertTrue((bars.to_utc(b, "utc-5").index == self.utc.index).all())
        with self.assertRaises(ValueError):
            bars.to_utc(b, "london")

    def test_bars_without_a_break_are_refused(self):
        t = pd.date_range("2026-01-05", periods=5000, freq="min")
        with self.assertRaises(ValueError):
            bars.server_clock(pd.DataFrame({"close": 1.0}, index=t))

    def test_every_step_of_an_hour_bar_is_not_a_break(self):
        b = self.utc.resample("1h").last().dropna()
        self.assertEqual(bars.server_clock(b), ("utc", 0))

    def test_gold_day(self):
        t = pd.DatetimeIndex(["2026-01-11 23:00", "2026-01-12 21:59", "2026-01-12 22:30", "2026-01-12 23:00"])
        day, keep = bars.gold_days(pd.DataFrame({"close": 1.0}, index=t))
        self.assertEqual([str(d.date()) for d in day[keep]], ["2026-01-12", "2026-01-12", "2026-01-13"])
        self.assertEqual(list(keep), [True, True, False, True])   # 22:30 UTC is inside the break


class Files(unittest.TestCase):
    def read(self, text, encoding="utf-8", **kw):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "bars.csv")
            with open(p, "w", encoding=encoding) as fh:
                fh.write(text)
            return bars.read_csv(p, **kw)

    def test_metatrader_export(self):
        b = self.read("<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>\t<VOL>\t<SPREAD>\n"
                      "2026.01.05\t23:01:00\t4001.100\t4002.000\t4000.500\t4001.500\t120\t0\t200\n"
                      "2026.01.05\t23:00:00\t4000.000\t4001.500\t3999.000\t4001.100\t110\t0\t240\n")
        self.assertEqual(str(b.index[0]), "2026-01-05 23:00:00")
        self.assertEqual(b["close"].tolist(), [4001.1, 4001.5])
        self.assertEqual(b["tick_volume"].tolist(), [110, 120])
        np.testing.assert_allclose(b["spread"], [0.24, 0.20])       # points of 0.001

    def test_metatrader_daily_export_has_no_time(self):
        b = self.read("<DATE>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>\t<VOL>\t<SPREAD>\n"
                      "2026.01.05\t4000.0\t4010.0\t3990.0\t4005.0\t9\t0\t20\n")
        self.assertEqual(str(b.index[0].date()), "2026-01-05")

    def test_plain_csv_with_a_timezone(self):
        b = self.read("time,open,high,low,close,spread\n"
                      "2026-01-05T18:00:00-05:00,1,2,0.5,1.5,0.25\n2026-01-05T18:01:00-05:00,1,2,0.5,1.5,0.35\n")
        self.assertEqual(str(b.index[0]), "2026-01-05 23:00:00")
        self.assertEqual(b["spread"].tolist(), [0.25, 0.35])        # already a price, left alone

    def test_semicolons_decimal_commas_and_utf16(self):
        b = self.read("\ntime;open;high;low;close\n2026-01-05 23:00;4000,5;4001,0;3999,0;4000,25\n", encoding="utf-16")
        self.assertEqual(b["close"].tolist(), [4000.25])

    def test_bars_of_another_size_are_refused(self):
        m5 = bars.five_minutes(synthetic.minutes(days=3))
        for rule in (yesterday, new_high):
            with self.assertRaisesRegex(ValueError, "needs D1 bars"):
                rule.run(m5)
        bars.check_size(m5, "M5")
        bars.check_size(synthetic.minutes(days=1), "M5")            # one-minute bars are joined
        bars.check_size(synthetic.days(30), "D1")

    def test_a_price_of_zero_or_a_blank_price_is_refused(self):
        head = "<DATE>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\n2026.01.05\t4000.0\t4010.0\t3990.0\t4005.0\n"
        for bad in ("2026.01.06\t0\t0\t0\t0\n", "2026.01.06\t4005.0\t\t3995.0\t4000.0\n"):
            with self.assertRaisesRegex(ValueError, "1 row .* 2026-01-06"):
                self.read(head + bad)

    def test_a_missing_column_is_named(self):
        with self.assertRaisesRegex(ValueError, "low"):
            self.read("time,open,high,close\n2026-01-05 23:00,1,2,1.5\n")


class Chance(unittest.TestCase):
    def test_two_sided_p(self):
        runs = np.array([-2.0, -1.0, 0.0, 1.0, 2.0])
        self.assertAlmostEqual(chance.two_sided(2.0, runs), 3 / 6)  # two of five runs are as far out
        self.assertAlmostEqual(chance.two_sided(9.0, runs), 1 / 6)  # never zero


class Vwap(unittest.TestCase):
    def test_flipping_a_minute_turns_it_upside_down(self):
        h, l, c = intraday.copies_of_day(100.0, np.array([103.0, 104.0]), np.array([99.0, 101.0]),
                                         np.array([102.0, 101.5]), np.array([[1, 1], [-1, 1], [-1, -1]], dtype=np.int8))
        self.assertEqual(c.tolist(), [[102.0, 101.5], [98.0, 97.5], [98.0, 98.5]])
        self.assertEqual(h.tolist(), [[103.0, 104.0], [101.0, 100.0], [101.0, 99.0]])
        self.assertEqual(l.tolist(), [[99.0, 101.0], [97.0, 97.0], [97.0, 96.0]])

    def test_away_and_back(self):
        line = np.full((1, 6), 100.0)
        c = np.array([[100.0, 104.0, 106.0, 107.0, 101.0, 103.0]])
        h, l = c + 0.5, c - 0.5
        l[0, 4] = 99.9                                              # dips through the line, closes above it
        minute = np.arange(6) + vwap.WARMUP
        away, back, minutes = vwap.first_trip(line, h, l, c, minute, 5.0)
        self.assertEqual((away[0], back[0], minutes[0]), (True, True, 2.0))
        away, back, _ = vwap.first_trip(line, h, l, c, minute, 20.0)
        self.assertEqual((away[0], back[0]), (False, False))

    def test_nothing_counts_before_the_warm_up(self):
        line = np.full((1, 3), 100.0)
        c = np.array([[130.0, 100.0, 100.0]])
        away, _, _ = vwap.first_trip(line, c, c, c, np.array([0, 1, 2]), 5.0)
        self.assertFalse(away[0])

    def test_quiet_on_random_walks(self):
        # forty short walks with nothing in them: about one in five should fall under p = 0.2, no more
        p = np.array([row(vwap.run(synthetic.minutes(days=15, seed=s), distances=(20,), copies=39),
                          "$20 away, came back")["p"] for s in range(1, 41)])
        self.assertTrue(0.05 <= np.mean(p < 0.2) <= 0.375, p)
        self.assertTrue(0.35 < np.mean(p) < 0.65, p)

    def test_all_days_the_same_is_no_finding(self):
        # when every real day did it and nearly every copy too, that is luck, not proof
        got = row(vwap.run(synthetic.minutes(days=30, seed=1), distances=(10,), copies=99), "$10 away")
        self.assertEqual(got["real"], 100.0)
        self.assertGreater(got["p"], 0.5)

    def test_finds_a_pull_toward_the_line(self):
        r = vwap.run(synthetic.minutes(days=60, seed=11, pull=0.01), distances=(20,), copies=199)
        got = row(r, "$20 away, came back")
        self.assertGreater(got["real"], got["chance"] + 8)
        self.assertLessEqual(got["p"], 0.01)


class OwnRule(unittest.TestCase):
    """A rule written by the user meets the same days and the same chance runs as the built-in one."""

    def test_the_vwap_rule_written_by_hand_gives_the_built_in_answer(self):
        def came_back(day):
            line = vwap.vwap_line(day.high, day.low, day.close, day.volume)
            away, back, _ = vwap.first_trip(line, day.high, day.low, day.close, day.minute, 20.0)
            return away, back

        b = synthetic.minutes(days=20, seed=2)
        got = intraday.run(b, came_back, copies=99, seed=7)["rows"][0]
        want = row(vwap.run(b, distances=(20,), copies=99, seed=7), "$20 away, came back")
        for key in ("n", "unit", "real", "chance", "band95", "p"):
            self.assertEqual(got[key], want[key])

    def test_a_result_in_dollars(self):
        # bought at the first close of the day and sold at the last one, on days that began with a rise
        def buy(day):
            return day.close[:, 59] > day.close[:, 0], day.close[:, -1] - day.close[:, 0]

        b = synthetic.minutes(days=20, seed=2)
        closes = b["close"].to_numpy().reshape(20, 1380)
        rose = closes[:, 59] > closes[:, 0]
        got = intraday.run(b, buy, copies=99)["rows"][0]
        self.assertEqual((got["n"], got["unit"]), (rose.sum(), "$"))
        self.assertAlmostEqual(got["real"], (closes[:, -1] - closes[:, 0])[rose].mean(), 2)

    def test_a_rule_that_never_applies_is_refused(self):
        with self.assertRaisesRegex(ValueError, "never applied"):
            intraday.run(synthetic.minutes(days=2), lambda day: (day.close[:, 0] < 0, day.close[:, 0] > 0), copies=9)

    def test_the_example_runs_without_a_file(self):
        done = subprocess.run([sys.executable, os.path.join(ROOT, "examples", "own_rule.py")], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("95% of chance runs", done.stdout)


class BigHour(unittest.TestCase):
    def five_minutes(self, closes, start="2026-01-06 08:00", wick=0.0):
        t = pd.date_range(start, periods=len(closes), freq="5min")
        c = np.array(closes, dtype=float)
        o = np.concatenate([[c[0]], c[:-1]])
        return pd.DataFrame({"open": o, "high": np.maximum(o, c) + wick, "low": np.minimum(o, c) - wick, "close": c},
                            index=t)

    def test_pullback_after_an_up_hour(self):
        up = list(np.linspace(4000, 4025, 12))
        back = [4020, 4014, 4013, 4015, 4016, 4018, 4020, 4022, 4024, 4026, 4028, 4030]
        t = big_hour.after(big_hour.hours(self.five_minutes(up + back)))
        self.assertEqual(len(t), 1)
        self.assertEqual(t["move"].iloc[0], 25.0)
        self.assertEqual(t["fell"].iloc[0], 12.0)                   # 4025 down to 4013
        self.assertEqual(t["rose"].iloc[0], 5.0)
        self.assertEqual(t["result"].iloc[0], 5.0)

    def test_an_hour_with_a_hole_is_left_out(self):
        b = self.five_minutes(list(np.linspace(4000, 4025, 12)) * 2)
        self.assertEqual(len(big_hour.after(big_hour.hours(b.drop(b.index[15])))), 0)

    def test_no_big_hour_is_refused(self):
        b = self.five_minutes(list(np.linspace(4000, 4005, 36)))
        with self.assertRaisesRegex(ValueError, "Fewer than two hours moved \\$10"):
            big_hour.run(b, moves=(10, 20), flips=500)

    def test_quiet_then_finds_a_snap_back(self):
        walk = big_hour.run(synthetic.minutes(days=90, seed=5), moves=(20,), flips=2000)
        self.assertGreater(row(walk, "$20 hour, gave back half or more")["p"], 0.05)
        snap = big_hour.run(synthetic.minutes(days=90, seed=5, snap=0.5), moves=(20,), flips=2000)
        got = row(snap, "$20 hour, gave back half or more")
        self.assertGreater(got["real"], got["chance"] + 5)
        self.assertLess(got["p"], 0.01)


class Yesterday(unittest.TestCase):
    def test_counts_a_known_series(self):
        # 21 days to set the size of an ordinary day, then up, down, down, up: two reversals in three pairs
        moves = [1, -1] * 11 + [1, -1, -1, 1]
        closes = 100 * np.cumprod(1 + np.array(moves) / 100)
        d = pd.DataFrame({c: closes for c in ("open", "high", "low", "close")},
                         index=pd.bdate_range("2026-01-05", periods=len(closes)))
        p = yesterday.pairs(d)
        self.assertEqual(p["reversed"].tolist()[-3:], [True, False, True])

    def test_sunday_bar_is_left_out(self):
        d = synthetic.days(60, seed=1)
        extra = d.iloc[[10]].copy()
        extra.index = [pd.Timestamp("2014-01-19")]                  # a Sunday
        both = pd.concat([d, extra]).sort_index()
        self.assertEqual(len(yesterday.pairs(both)), len(yesterday.pairs(d)))

    def test_quiet_then_finds_a_habit(self):
        self.assertGreater(row(yesterday.run(synthetic.days(1500, seed=4), shuffles=2000), "every day")["p"], 0.05)
        got = row(yesterday.run(synthetic.days(1500, seed=4, reverse=0.58), shuffles=2000), "every day")
        self.assertGreater(got["real"], got["chance"] + 4)
        self.assertLess(got["p"], 0.01)

    def test_false_alarms_come_at_the_promised_rate(self):
        # 300 random walks: about 5% should fall under p = 0.05 by luck, and they should not bunch up
        p = [row(yesterday.run(synthetic.days(400, seed=s), shuffles=500), "every day")["p"] for s in range(300)]
        self.assertTrue(0.02 <= np.mean(np.array(p) < 0.05) <= 0.09, np.mean(np.array(p) < 0.05))


class NewHigh(unittest.TestCase):
    def test_sunday_evening_joins_monday(self):
        t = pd.DatetimeIndex(["2026-01-09", "2026-01-11", "2026-01-12"])
        d = pd.DataFrame({"open": [1, 5, 4], "high": [2, 9, 6], "low": [0, 4, 3], "close": [1, 4, 5]}, index=t, dtype=float)
        f = bars.weekdays(d, sunday="join")
        self.assertEqual(len(f), 2)
        self.assertEqual(f.loc["2026-01-12", ["open", "high", "low", "close"]].tolist(), [5, 9, 3, 5])

    def test_wild_and_quiet_spells_are_no_finding(self):
        # 60 walks: about one in twenty should fall under p = 0.05
        p = [row(new_high.run(synthetic.days(700, seed=s, swings=0.4), runs=500),
                 "new 20-day high, closed back under the old one")["p"] for s in range(60)]
        self.assertLessEqual(np.mean(np.array(p) < 0.05), 0.15, p)

    def test_a_new_high_is_above_the_twenty_days_before(self):
        high = np.array([10.0] * 20 + [10.0, 11.0, 10.5, 12.0])
        made, _ = new_high.breaks(high)
        self.assertEqual(np.flatnonzero(made).tolist(), [21, 23])

    def test_quiet_then_finds_a_follow_through(self):
        walk = new_high.run(synthetic.days(1500, seed=2), runs=1000)
        self.assertGreater(row(walk, "5 days after a new 20-day high")["p"], 0.05)
        trend = new_high.run(synthetic.days(1500, seed=2, follow=0.4), runs=1000)
        got = row(trend, "5 days after a new 20-day high")
        self.assertGreater(got["real"], got["chance"])
        self.assertLess(got["p"], 0.01)


class MadeUpGold(unittest.TestCase):
    def test_swings_bring_quiet_and_wild_spells(self):
        size = np.log(synthetic.days(3000, seed=1, swings=0.4)["close"]).diff().abs()
        self.assertGreater(size.autocorr(5), 0.1)
        self.assertLess(abs(np.log(synthetic.days(3000, seed=1)["close"]).diff().abs().autocorr(5)), 0.06)


class CommandLine(unittest.TestCase):
    def test_a_missing_file_gives_one_line(self):
        with self.assertRaisesRegex(SystemExit, "no_such_file"):
            main(["yesterday", "--csv", "no_such_file.csv"])

    def test_from_and_to_are_not_ignored_with_a_file(self):
        with self.assertRaisesRegex(SystemExit, "--mt5 only"):
            main(["yesterday", "--csv", "no_such_file.csv", "--from", "2020-01-01"])

    def test_reads_a_file_and_prints_a_table(self):
        with tempfile.TemporaryDirectory() as d:
            p, out = os.path.join(d, "d1.csv"), os.path.join(d, "out.json")
            synthetic.days(300, seed=1).to_csv(p, index_label="time")
            text = io.StringIO()
            main(["yesterday", "--csv", p, "--json", out], out=text)
            self.assertIn("every day", text.getvalue())
            with open(out, encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["rule"], "yesterday")

    def test_the_example_gives_the_saved_answer(self):
        with open(EXPECTED, encoding="utf-8") as fh:
            want = json.load(fh)
        got = demo()
        self.assertEqual(set(got), set(want))
        for key in want:
            for a, b in zip(got[key]["rows"], want[key]["rows"]):
                self.assertEqual((a["name"], a["n"]), (b["name"], b["n"]))
                self.assertAlmostEqual(a["real"], b["real"], 1)
                self.assertAlmostEqual(a["chance"], b["chance"], 1)
        self.assertIn("chance", table(got["vwap, nothing planted"]))


if __name__ == "__main__":
    unittest.main()
