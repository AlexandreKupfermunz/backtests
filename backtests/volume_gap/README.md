# volume_gap: footprint volume gaps on the NQ

**Question.** A "volume gap" is an impulse candle with little volume in the middle, the POC of the candles before
just above, the POC of the candles after just below, and imbalances in the direction of the gap.
Does a limit order inside the gap, when price comes back, give an edge?

**Short answer.** No, nothing beats chance after costs (NQ and ES).
The exact setting loses on 11 of 12 exits in discovery. Grid: 847 776 settings, p = 0.32, no cell passes
Benjamini-Hochberg. The 3 NQ settings checked in validation all fall back to zero or below.
Full report (French): `reports/REPORT_VOLUME_GAP.md`.

## Layout
```
volume_gap/
  config.py        paths, calendar, costs, imbalance rules
  lib/
    bars.py        range bars of the session, kept days, periods
    footprint.py   t minute candles and footprint (M2 for NQ, 1 tick bars for ES), imbalances
    gaps.py        detection: zones, volume test (single candle / cumulative), POC before / after, imbalances
    trades.py      limit orders inside the gap (4 levels) and 12 exits, mirror trade
    grid.py        settings grid (matrix products)
    report.py      one position at a time, summary
  scripts/         v01 ... v06, run in order; _paths.py puts config and lib on the import path
  examples/        the screenshots that defined the idea
  reports/         written report
  results/         pre-registration, CSV, images (examples/)
  data_cache/      intermediate files (rebuilt by v01 and v02; not in git)
```
Data: `../nq_footprint/data_cache/NQ_ny_ba.parquet` and `ES_1R_ny_ba.parquet` (set `VG_DATA` to change).

## How to run
```
cd scripts
python v01_candles.py NQ ES
python v02_events.py
python v03_discovery.py
python v04_reference.py
python v05_validation.py
python v06_plot_gaps.py
```
