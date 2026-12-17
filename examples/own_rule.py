"""Test a rule of your own.

python examples/own_rule.py XAUUSD_M1.csv       one-minute bars exported from MetaTrader 5
python examples/own_rule.py                     made-up gold, where the rule has nothing to find
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from xauusd_rules import bars, intraday, synthetic, table  # noqa: E402


def first_hour_holds(day):
    """Does the first hour of the gold day set its direction?"""
    first_hour = day.close[:, 59] - day.close[:, 0]
    the_rest = day.close[:, -1] - day.close[:, 59]
    return first_hour != 0, first_hour * the_rest > 0


if __name__ == "__main__":
    gold = bars.to_utc(bars.read_csv(sys.argv[1])) if len(sys.argv) > 1 else synthetic.minutes(40)
    print(table(intraday.run(gold, first_hour_holds)))
