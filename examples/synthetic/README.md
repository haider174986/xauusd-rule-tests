# The four rules on made-up gold

`python -m xauusd_rules demo` makes up its own bars, so it needs no data and gives the same answer on every PC. [expected.json](expected.json) holds that answer and the tests compare with it. [output.txt](output.txt) is what it prints.

Every rule runs twice on the same random numbers:

| Rule | Nothing in it | Planted effect | What the rule then says |
|---|---|---|---|
| `vwap` | 40 days of coin flips | every minute price gives back 1% of its distance from the VWAP | after a $20 stretch price came back on 94% of days, chance gives 75% (p = 0.01) |
| `big-hour` | 120 days of coin flips | the hour after a $20 hour gives 60% of it back | 74% of big hours were given back by half or more, chance gives 40.5% (p = 0.0005) |
| `yesterday` | 1,500 days of coin flips | 58% of days go against the day before | 60% of days reversed, chance gives 50% (p = 0.0005) |
| `new-high` | 1,500 days of coin flips | price drifts up 0.4% a day for 5 days after a new 20-day high | 5 days later price was up 2.12%, other days of the same year 1.41% (p = 0.001) |

With nothing planted, one of the 13 comparisons still falls under p = 0.05: the VWAP rule at $20, with p = 0.0149. That is luck. Over 200 random walks it happens about as often as it should, see [false_alarms.py](../false_alarms.py). It is also why one p value on one sample proves little.

## How the bars are made

- One-minute bars start at $4,000 and move by a normal random number each minute, about $0.80 at night and $2 in the New York morning. Wicks and volume are random too.
- Daily bars start at $1,300 and move about 0.6% a day, up or down by a coin.
- The daily break, the weekends and New York's clock changes are where they are in real gold bars, so the same code reads both.

The code is in [synthetic.py](../../xauusd_rules/synthetic.py). Change `pull`, `snap`, `reverse` or `follow` to see how small an effect has to get before a rule misses it.
