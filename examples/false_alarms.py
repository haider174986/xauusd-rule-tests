"""How often does each rule cry wolf?

Runs every rule on made-up gold with nothing in it and counts how often p falls under 0.05. A sound test does
that about 5% of the time. The made-up gold has quiet and wild spells, as real gold does, because a test can be
fooled by those alone. Takes about a quarter of an hour: python examples/false_alarms.py [random walks, 200]
"""
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from own_rule import first_hour_holds  # noqa: E402
from xauusd_rules import big_hour, intraday, new_high, synthetic, vwap, yesterday  # noqa: E402

SWINGS = 0.4
TRIES = {
    "vwap": lambda s: vwap.run(synthetic.minutes(40, seed=s, swings=SWINGS), copies=200),
    "big-hour": lambda s: big_hour.run(synthetic.minutes(60, seed=s, swings=SWINGS), moves=(10, 20), flips=1000),
    "yesterday": lambda s: yesterday.run(synthetic.days(1000, seed=s, swings=SWINGS), shuffles=1000),
    "new-high": lambda s: new_high.run(synthetic.days(1000, seed=s, swings=SWINGS), runs=1000),
    "own rule": lambda s: intraday.run(synthetic.minutes(40, seed=s, swings=SWINGS), first_hour_holds, copies=200, seed=s),
}


def main(walks: int) -> None:
    print("%-58s %12s %12s" % ("%d random walks" % walks, "p < 0.05", "p < 0.20"))
    for rule, run in TRIES.items():
        p = defaultdict(list)
        for seed in range(1, walks + 1):
            for row in run(seed)["rows"]:
                p[row["name"]].append(row["p"])
        for name, values in p.items():
            low, fairly = (100 * sum(v < limit for v in values) / len(values) for limit in (0.05, 0.20))
            print("%-58s %11.1f%% %11.1f%%" % (rule + ": " + name, low, fairly), flush=True)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 200)
