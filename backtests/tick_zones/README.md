# tick_zones: reaction zones and convexity with NQ tick data (1T)

**Questions.**
1. Do known levels (round numbers, previous day and overnight levels, naked POCs, 1T absorption zones, option open interest)
   make price react more than random levels?
2. Can the size of the next big move be predicted, and is that enough to make money (convexity)?
3. Does the trend + noise band strategy (`../trend_noise_band`) survive on 6 new months (Sep 2023 -> Feb 2024)?

**Short answers.**
1. No. Round numbers, previous day / overnight levels and absorption zones reject as often as placebo levels
   (the same level shifted by +-17 / +-41 points). 0 candidates in every family.
2. The size of the next 30 minutes is very predictable (R2 0.62), but almost all of it comes from the hour and recent
   volatility; the order flow adds almost nothing, and the direction is not predictable. A +-5 point bracket loses
   in every decile. Profiting from size alone would need options.
3. The full noise band rule FAILS on the new months (-12.6R on 85 trades, INCOMPATIBLE with the pre-registered limit).
   Only the 09:40-09:55 version is still alive, with too few new trades to prove anything.
The full written report (French) is not in this folder yet; this README sums it up.

## Data
`Quant/Data/NQ_20230904_20261217.zip` (Sierra Chart 1S, 1R and 1T, New York time, real unadjusted contract prices),
Sep 2023 -> Dec 2026. Options: Databento files in `Quant/Databendo` (March 2024 only).

## Layout
```
tick_zones/
  tools/convert_1t.cpp       1T text -> data_cache/sec_*.bin (one row per second: aggressive orders, big orders,
                             sweeps) and fp_*.bin (exact footprint per minute and per price)
  tools/level_engine.cpp     shared level engine (events, race to +-B points, fade / break trades)
  scripts/common.py          binary readers, sessions, rolls, frozen periods
  scripts/build_sessions.py  sessions, RTH, overnight, POC / VAH / VAL, contracts, periods
  scripts/make_levels_static.py, absorption_scan.py, make_levels_absorption.py, options_levels.py   levels and placebos
  scripts/analyze_events.py  tables, gap to placebo, Benjamini-Hochberg
  scripts/features.py, predict.py, momentum_check.py, momentum_rule.py, bracket_levels.py   convexity
  scripts/noise_band_oos.py  noise band on the 6 new months
  scripts/profile_shapes.py  previous day profile shapes, 80 % rule
  scripts/straddle_check.py  0DTE straddles, March 2024
  scripts/recode_check.py    independent recode (300 / 300 identical)
  results/                   pre-registrations and all tables
  data_cache/                binary files (about 5 GB, not in git)
```

## How to run
```
g++ -O2 -std=c++17 tools/convert_1t.cpp -o tools/convert_1t
g++ -O2 -std=c++17 tools/level_engine.cpp -o tools/level_engine
python scripts/build_sessions.py
python scripts/make_levels_static.py
./tools/level_engine levels.bin events.bin 40      # from the tick_zones folder (or set TICK_ZONES_CACHE)
python scripts/analyze_events.py events.bin round
```
Periods: hold-out A 2023-09-01 -> 2024-02-23 (used once, for the noise band), discovery 2024-02-26 -> 2025-08-25,
validation 2025-08-26 -> 2026-06-23, hold-out B 2026-06-24 -> end (never opened).
