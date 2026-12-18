# XAUUSD rule tests

Do popular gold trading rules beat chance? This Python tool runs four of them on your own bars, from MetaTrader 5 or a CSV file. Beside every result it prints what the same rule gives when chance decides, so you can see whether there is anything in it. You can also [test a rule of your own](#test-a-rule-of-your-own).

```
$ python -m xauusd_rules big-hour --mt5 XAUUSDm --from 2025-08-01 --to 2026-08-04
Does gold give a big hour back in the next hour, or carry on?
5,661 hours, 2025-08-01 to 2026-08-04

                                               n      real    chance  95% of chance runs         p
$20 hour, gave back half or more             644     39.0%     40.3%  37.3% to 43.3%        0.3902
$20 hour, carried on                         644     50.0%     50.0%  46.1% to 53.9%        1.0000
$20 hour, average result of following it     644     $0.19     $0.00  -$2.13 to $2.13       0.8494
```

After an hour that moved $20, gold gave half of it back 39% of the time. A coin flip gives 40.3%, so the pullback that traders wait for is no more than the usual swing. (The full output also has the $10 and the $30 hours.)

## The four rules, on Exness bars

| Rule | Command | Cases | Gold | Chance | 95% of chance runs | p |
|---|---|---|---|---|---|---|
| [Gold comes back to its VWAP](https://techkick.me/blog/gold-return-to-vwap) the same day, after a $20 stretch | `vwap` | 233 days | 82.0% | 83.4% | 78.9% to 87.7% | 0.55 |
| [A $20 hour gives half back](https://techkick.me/blog/gold-pullback-after-20-dollar-hour) in the next hour | `big-hour` | 644 hours | 39.0% | 40.3% | 37.3% to 43.3% | 0.39 |
| [Gold reverses the day before](https://techkick.me/blog/gold-previous-day-reversal) | `yesterday` | 3,079 days | 51.7% | 49.9% | 48.1% to 51.6% | 0.036 |
| [A new 20-day high](https://techkick.me/blog/gold-new-20-day-high) closes back under the old one | `new-high` | 456 highs | 40.4% | 47.7% | 43.7% to 51.7% | 0.0002 |
| Change in the 5 days after a new 20-day high | `new-high` | 456 highs | 0.18% | 0.32% | -0.02% to 0.69% | 0.45 |

The first two use one-minute and five-minute bars from 1 August 2025 to 4 August 2026. The yesterday rule uses daily bars of 2014 to 2025. The new-high rule uses daily bars from January 2014 to 25 September 2026. All 23 comparisons are in [results/exness.json](results/exness.json). Four of them fall under p = 0.05, where luck alone would put about one:

- After a $5 or $10 stretch, gold came back to its VWAP a little less often than chance, not more.
- It reversed the day before a little more often than chance. Betting on that earned -0.001% a day, before the spread.
- More of its new 20-day highs held until the close than chance gives. The 5 and 20 days after them were no better than other days of the same year.

## Run it

You need Python 3.9 or newer.

```
git clone https://github.com/haider174986/xauusd-rule-tests
cd xauusd-rule-tests
pip install -r requirements.txt
python -m xauusd_rules demo
```

`demo` needs no data. It runs every rule on made-up gold, once with nothing in it and once with an effect planted. The [example](examples/synthetic) explains its output.

**From MetaTrader 5 (Windows).** Open the terminal, log in, then:

```
pip install MetaTrader5
python -m xauusd_rules vwap --mt5 XAUUSD --from 2025-08-01 --to 2026-08-01
```

Use the symbol name that your Market Watch shows. The tool reads bars and nothing else.

**From a file.** In MetaTrader 5, right-click Market Watch, choose Symbols, open the Bars tab, click Request and then Export. Any CSV file with time, open, high, low and close works too.

```
python -m xauusd_rules yesterday --csv XAUUSD_Daily.csv
```

| Command | Bars | Looks at |
|---|---|---|
| `vwap` | M1 | $5, $10, $20 and $40 away from the VWAP since 6 p.m. New York |
| `big-hour` | M5 | hours that moved $10, $20 and $30 |
| `yesterday` | D1 | every day, and the day after a big day |
| `new-high` | D1 | the day of the break, and 5 and 20 days later |

`python -m xauusd_rules vwap --help` prints the exact rule and how chance is made for it. `--json FILE` saves the figures.

## Test a rule of your own

For a rule that plays out inside one day, write a function that looks at that day and returns two things: did the rule apply, and what came of it. What came of it is true or false, or a result in dollars.

```python
from xauusd_rules import bars, intraday, table

def first_hour_holds(day):
    """Does the first hour of the gold day set its direction?"""
    first_hour = day.close[:, 59] - day.close[:, 0]
    the_rest = day.close[:, -1] - day.close[:, 59]
    return first_hour != 0, first_hour * the_rest > 0

gold = bars.to_utc(bars.read_csv("XAUUSD_M1.csv"))
print(table(intraday.run(gold, first_hour_holds)))
```

On the year of one-minute Exness bars used above, the first hour set the direction on 51.8% of 249 days. Chance gives 50.0%, and anything from 43.4% to 56.6% is within luck.

The columns of `day.high`, `day.low` and `day.close` are the minutes from 6 p.m. New York. The rows are 1,001 versions of the day: the real one first, then 1,000 copies in which the direction of every minute is a coin flip. The function runs on all of them in the same way, and that is where the chance figure comes from.

The copies have no trend. A rule that only buys will therefore look good in any year in which gold rose.

[examples/own_rule.py](examples/own_rule.py) is this example, ready to run.

## What "chance" means here

A hit rate on its own says little. Gold comes back to its VWAP on most days because an average follows the price. Each rule therefore gets a chance of its own, made from the same bars:

| Rule | What is left to chance | What stays as it was |
|---|---|---|
| `vwap` | the direction of every minute | its size, wicks, volume and time of day |
| `big-hour` | the direction of the big hour | its size, and the hour that followed |
| `yesterday` | which day follows which | every day's own move |
| `new-high` | the order of the days, then the dates of the highs inside their year | every day's gap, body and wicks, and the number of highs a year |

p is the share of chance runs that land at least as far from the chance average as the real figure, on either side. The real figure counts as one more run: p is (that number of runs + 1) / (all chance runs + 1). So p is never zero.

## Can you trust the test?

A test that always finds something is worthless. So every rule was run on 200 random walks, where there is nothing to find. The made-up gold has quiet and wild spells, as real gold does. p fell under 0.05 in 3.5% of those comparisons on average, and in no more than 6.7% for any single one. About 5% is right. The [full table](examples/false_alarms.txt) comes from `python examples/false_alarms.py`.

The tool prints how many new 20-day highs there were. It does not test that number. On made-up gold with quiet and wild spells, as long as the daily Exness sample, a test of the count raised a false alarm about one time in four.

The first version of the VWAP rule failed that check. It judged the gap by drawing whole weeks again, and on 40-day samples it raised an alarm on up to 77% of random walks. It now counts chance runs.

## Limits

- The VWAP rule was written down before any result was looked at. The other three were not, so read their p values with more care.
- The results come from one broker's bid prices. Tick volume counts price changes, not contracts.
- Results are before the spread and the overnight cost. The median spread of the big hours was $0.24.
- The tool reads the broker's clock from the daily break in your bars. A server on European summer time is an hour off for a few weeks a year. On less than about two months of bars around a change of the clocks, set the clock by hand with `--clock`.
- The price bars belong to the broker and are not in this repository.

## Tests

`python -m unittest` runs 43 tests in about half a minute, without MetaTrader.

## Who made this

[Tech Kick](https://techkick.me), which sells a gold trading bot for MetaTrader 5. The tool works without it. Our other studies of gold are at [techkick.me/research](https://techkick.me/research). Found a mistake? [Open an issue](https://github.com/haider174986/xauusd-rule-tests/issues).

We are not affiliated with Exness or MetaQuotes. Nothing here is advice to trade. Licence: [MIT](LICENSE).
