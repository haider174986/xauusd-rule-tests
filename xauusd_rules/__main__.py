"""python -m xauusd_rules --help"""
from __future__ import annotations

import argparse
import json
import sys

from . import __version__, bars, big_hour, new_high, synthetic, vwap, yesterday

RULES = {"vwap": vwap, "big-hour": big_hour, "yesterday": yesterday, "new-high": new_high}


def table(result: dict) -> str:
    """The result of one rule as text."""
    s = result["sample"]
    counts = ", ".join("%s %s" % (f"{v:,}", k.replace("_", " ")) for k, v in s.items() if isinstance(v, int))
    lines = [result["question"], "%s, %s to %s" % (counts, s["first"], s["last"]), ""]
    width = max(len(r["name"]) for r in result["rows"])
    lines.append("%-*s  %6s  %8s  %8s  %-20s  %6s" % (width, "", "n", "real", "chance", "95% of chance runs", "p"))
    for r in result["rows"]:
        digits = max(1, max(len(("%r" % x).partition(".")[2]) for x in (r["real"], r["chance"], *r["band95"])))

        def show(x: float) -> str:
            text = "%.*f" % (digits, abs(x))
            return ("-" if x < 0 else "") + ("$" + text if r["unit"] == "$" else text + "%")

        lines.append("%-*s  %6d  %8s  %8s  %-20s  %6.4f" % (
            width, r["name"], r["n"], show(r["real"]), show(r["chance"]),
            "%s to %s" % (show(r["band95"][0]), show(r["band95"][1])), r["p"]))
    low = sum(r["p"] < 0.05 for r in result["rows"])
    lines += ["", "%d comparisons, %d under p = 0.05. Luck alone puts about 1 in 20 there." % (len(result["rows"]), low)]
    return "\n".join(lines)


def demo() -> dict:
    """Every rule on made-up gold: once with nothing in it, once with an effect planted. Seed 1 throughout."""
    return {
        "vwap, nothing planted": vwap.run(synthetic.minutes(40), distances=(10, 20), copies=200),
        "vwap, a pull toward the line": vwap.run(synthetic.minutes(40, pull=0.01), distances=(10, 20), copies=200),
        "big-hour, nothing planted": big_hour.run(synthetic.minutes(120), moves=(20,), flips=2000),
        "big-hour, the next hour gives 60% back": big_hour.run(synthetic.minutes(120, snap=0.6), moves=(20,), flips=2000),
        "yesterday, nothing planted": yesterday.run(synthetic.days(), shuffles=2000),
        "yesterday, 58% of days reverse": yesterday.run(synthetic.days(reverse=0.58), shuffles=2000),
        "new-high, nothing planted": new_high.run(synthetic.days(), runs=2000),
        "new-high, five strong days after a break": new_high.run(synthetic.days(follow=0.4), runs=2000),
    }


def load(args: argparse.Namespace, rule):
    if args.csv:
        b = bars.read_csv(args.csv, args.point)
    else:
        if not (args.start and args.end):
            raise SystemExit("--mt5 needs --from and --to, for example --from 2025-08-01 --to 2026-08-01")
        b = bars.read_mt5(args.mt5, rule.TIMEFRAME, args.start, args.end, args.mt5_path)
    return b if rule.TIMEFRAME == "D1" else bars.to_utc(b, args.clock)


def main(argv: list[str] | None = None, out=None) -> int:
    out = out or sys.stdout
    parser = argparse.ArgumentParser(prog="python -m xauusd_rules", description=(
        "Test a popular gold trading rule against chance, on your own bars."))
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="rule", required=True)
    for name, rule in RULES.items():
        p = sub.add_parser(name, help="%s (needs %s bars)" % (rule.QUESTION, rule.TIMEFRAME),
                           description=rule.__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
        source = p.add_mutually_exclusive_group(required=True)
        source.add_argument("--csv", metavar="FILE", help="bars exported from MetaTrader 5, or a plain CSV file")
        source.add_argument("--mt5", metavar="SYMBOL", help="read from the MetaTrader 5 open on this PC, e.g. XAUUSD")
        p.add_argument("--from", dest="start", metavar="DATE", help="first day, with --mt5")
        p.add_argument("--to", dest="end", metavar="DATE", help="last day, with --mt5")
        p.add_argument("--mt5-path", metavar="EXE", help="which terminal64.exe, if several are open")
        p.add_argument("--clock", default="auto", help="the broker's clock: auto, utc, utc+3, new-york+7")
        p.add_argument("--point", type=float, help="size of one point, if the spread in a CSV file is in points")
        p.add_argument("--json", metavar="FILE", help="also write the result to this file")
    p = sub.add_parser("demo", help="all four rules on made-up gold, where the right answer is known")
    p.add_argument("--json", metavar="FILE", help="also write the results to this file")
    args = parser.parse_args(argv)

    if args.rule == "demo":
        result = demo()
        text = "\n\n\n".join("== %s ==\n%s" % (k, table(v)) for k, v in result.items())
    else:
        rule = RULES[args.rule]
        try:
            result = rule.run(load(args, rule))
        except ValueError as e:
            raise SystemExit(str(e))
        text = table(result)
    print(text, file=out)
    if args.json:
        with open(args.json, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(result, fh, indent=1)
            fh.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
