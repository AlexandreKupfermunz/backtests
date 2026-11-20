# box_us_open: 09:00-09:30 box breakout (New York) + prop firm rules

**Question.** Does the breakout of the box before the US open give an edge on ES and NQ (mini and micro)?
And does a Phidias, Bulenox or Tradeify account have a positive EV with this strategy?

**Short answer.** The strategy has no edge (p = 0.11 at best, nothing in validation).
A small positive EV comes only from the rules of Tradeify Miami V2 (static drawdown, immediate payouts),
even with a strategy without any edge. Phidias Express to Live: about zero. Bulenox: negative.
Full report (French): `reports/REPORT_BOX_US_OPEN.md`.

## Layout
```
box_us_open/
  scripts/      one script per step (p00 ... p06); _paths.py = paths and frozen calendar
  lib/
    markets.py    tick values, commissions, fixed distances
    days.py       box, window of the day, ATR, overnight direction, box size
    engine.py     entries, stops, targets, exits (worst case inside a bar), mirror trade
    grid_def.py   the grid: 48 signals x 10 stops x 12 targets x 5 filters
    stats.py      t, random test, Benjamini-Hochberg, Deflated Sharpe
    propfirm.py   Monte Carlo of the accounts (Phidias E2L, Tradeify Miami V2, Bulenox Option 2)
  reports/      written report
  results/      pre-registration, CSV, JSON
  data_cache/   bars, days, grid (not in git)
```

## Data
Bars from `previous_range`: copy `previous_range/data_cache/bars_ES.parquet` and `bars_NQ_p1..p4.parquet`
(merged into `bars_NQ.parquet`) into `box_us_open/data_cache/` before running.

## How to run
```
cd scripts
python p00_engine_sanity.py
python p01_days.py ES NQ
python p02_grid.py ES 1 ; python p02_grid.py ES 2 ; python p02_grid.py NQ 1 ; python p02_grid.py NQ 2
python p03_discovery.py
python p04_validation.py
python p05_independent_check.py
python p06_montecarlo.py
```
Calendar: discovery 2024-02-26 -> 2025-08-25, validation 2025-08-26 -> 2026-06-23, hold-out never computed.
