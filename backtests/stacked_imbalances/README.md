# stacked_imbalances: stacked diagonal imbalances used as support / resistance ("3 in a row")

**Question.** When price comes back to a stack of 2 / 3 / 4 diagonal imbalances (ratio x) that has not reacted yet,
and the market is calm, does a contrarian limit order on the stack give an edge?

**Short answer.** No, on NQ and ES. The exact setting (1 min, 3 imbalances in a row at 400 %, order valid 2 h)
has 0 positive exits out of 55, in discovery and in validation. It loses even before commission.
The opposite trade (the breakout) does better in 84 % of the NQ settings: price tends to go through the stack.
One NQ cell just passes the random test but is REJECTED in validation.
Full report (French): `reports/REPORT_STACKED_IMBALANCES.md`.

## Layout
```
stacked_imbalances/
  config.py        paths, calendar, thresholds, distances (arming, invalidation), costs
  lib/
    stacks.py      stacks of imbalances in each candle (1 point rows on the NQ)
    engine.py      arming, invalidation, 5 limit orders, 11 exits, mirror trade (numba)
    features.py    volatility at the fill
    grid.py        settings grid, sums per day, random test
    trades.py      trade list of one setting (one position at a time), summary
  scripts/         s01 ... s04; _paths.py puts config and lib on the import path
  reports/         written report
  results/         pre-registration, CSV, images (examples/)
  data_cache/      intermediate files (rebuilt by s01; not in git)
```
Uses the footprints in `../volume_gap/data_cache` (run `volume_gap/scripts/v01_candles.py NQ ES` first).

## How to run
```
cd scripts
python s01_outcomes.py
python s02_discovery.py
python s03_validation.py
python s04_plot.py
```
