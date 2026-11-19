# nq_footprint: "blocking" footprint strategy on the NQ

**Question.** If the volume POC of a 2 min candle is in the lower wick and the value area is below the middle
of the candle, should we buy at market (buyers blocked the drop)? The short is the mirror.

**Short answer.** No, nothing beats chance after costs.
1 508 928 settings (8 672 signals x 174 exits): 2 399 have t > 2, chance gives 2 332 (p = 0.47).
None of the 16 cells passes Benjamini-Hochberg. Hand recode: 100 trades out of 100 identical.
Full report (French): `reports/REPORT_FOOTPRINT.md`.

The footprint is rebuilt from 4 tick range bars (method M2 "path", chosen on ES where 1 tick bars exist).
It is good for the POC, the value area and the delta, and poor for imbalances (above all in the wicks).

Follow-up study: `studies/midday/` (imbalances and speed between 11:00 and 14:00).

## Layout
```
nq_footprint/
  scripts/          f01 ... f11, run in order; _paths.py = paths and frozen calendar
  lib/
    footprint.py    footprint rebuild, POC, value area, imbalances
    exits.py        the exits (fixed TP/SL, ATR, trailing, breakeven, time)
    fp_signals.py   the 8 672 signals and their filters
    fp_trades.py    trade list, summary, drawdown
  studies/midday/   follow-up study (own README)
  reports/          written report
  results/          pre-registration, CSV
  data_cache/       bars, candles, exits, grid (not in git)
```
Some internal labels (signal families such as `A_geometrie`, `B_delta_bougie`, exit families such as `T3_bougie_R`)
stay in French because they are stored in the frozen pre-registration and selection files.

## Data
- NQ: `pre_open_box/data_cache/nq_fresh/raw_NQ_1000D.parquet` (4 tick range bars, Sierra Chart).
- ES: 4 tick and 1 tick range bars (`ES_4R`, `ES_1R`), only to choose the rebuild method.

## How to run
```
cd scripts
python f01_bars.py NQ ES_4R ES_1R        # bars with bid/ask, New York time
python f02_reconstruction_check.py       # choice of the rebuild method on ES (M2 path)
python f03_footprints.py                 # 2 min candles and footprints (M2); also "M1" and "M3"
python f04_descriptive.py
python f05_outcomes.py disc              # exits, discovery (then val, all=1, delay=2, ...)
python f06_grid.py 0 60                  # grid + random test, in chunks (181 in total)
python f06_grid.py 60 120
python f06_grid.py 120 181
python f07_selection.py                  # BH, Deflated Sharpe, frozen selection
python f08_validation.py
python f09_robustness.py
python f10_independent_check.py          # hand recode, trade by trade
python f11_window_check.py               # base signal per time window
```
The hold-out (2026-06-24 -> 2026-11-18) was never opened.
