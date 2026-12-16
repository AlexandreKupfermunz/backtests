# leg_fibo: legs + Fibonacci 62-79 % + volume profile of the leg (NQ, ES)

**Idea.** A leg goes from a low L to a high H, then price comes back. In the 62-79 % retracement zone
(70.5 % in the middle), with the POC of the leg's volume profile nearby and a trend on 10-15 min,
a reaction candle should be a good long (shorts are the mirror).

**Short answer.** No. The 62-79 % zone behaves like any other level, and the POC of the leg changes nothing stable.
At 70.5 %, price sees the leg high again 29 % of the time, the same as chance (29.5 %).
The exact setting was REJECTED (NQ -0.08R on 89 trades, then -0.37R on 39 trades).
Grid: 107 142 settings, p = 0.44, no cell passes Benjamini-Hochberg.
Full report (French): `reports/REPORT_LEG_FIBO.md`.

## Layout
```
leg_fibo/
  config.py     paths, calendar, costs, rules (zone, invalidation, timeframes)
  lib/          bars, legs (zigzag + profiles), engine (entries, stops, targets), grid, trend, previous areas, round 2
  scripts/      j00 ... j13, run in order; _paths.py puts config and lib on the import path
  reports/      written report
  results/      pre-registration, CSV, PNG examples
  data_cache/   intermediate files (not in git)
```

## Data
Reads the bars made by `nq_footprint` (`nq_footprint/data_cache/NQ_ny_ba.parquet`, `ES_1R_ny_ba.parquet`).

## How to run
```
cd scripts
python j00_minutes.py
python j01_build.py
... then j02 ... j13 in order
```
Calendar: discovery 2024-02-26 -> 2025-08-25, validation 2025-08-26 -> 2026-06-23. The hold-out is never loaded.
