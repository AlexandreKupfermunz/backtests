# previous_range: does price come back to the range of an older open?

**Question.** At an open (Asia, Europe, New York), when price is outside the range of a previous open,
does it come back to it more often than it moves away? Can it be traded?

**Short answer.** No. Price touches the old range as often as a mirror level at the same distance on the other side
(37.2 % vs 37.2 %). 235 224 settings: p = 0.20, no cell passes Benjamini-Hochberg.
The 3 New York settings checked in validation all lose. Hand recode: 311 trades out of 311 identical.
Full report (French): `reports/REPORT_PREVIOUS_RANGE.md`.

## Layout
```
previous_range/
  scripts/      p00 ... p08; _paths.py = paths and frozen calendar
  lib/
    markets.py    ticks, micros, costs of the 7 assets
    sessions.py   the 3 opens in local time, holidays, half days
    ranges.py     opens, ranges, references, D, events
    engine.py     the 363 exits (target, stop, time), normal and mirror trade
    signals.py    the 54 signals per cell
  reports/      written report
  results/      pre-registration, CSV, JSON
  data_cache/   light copies of the bars (p00), events, exits, grid (not in git)
```

## Data
Bars converted to New York time by `pre_open_box`:
NQ = `pre_open_box/data_cache/nq_fresh/NQ1000D_ny.parquet`; ES, GC, BTC, CL, 6E, RTY = `pre_open_box/data_cache/multi/<asset>_ny.parquet`.

## How to run
```
cd scripts
python p00_export.py NQ ES GC BTC CL 6E RTY
python p01_events.py NQ ES GC BTC CL 6E RTY
python p02_descriptive.py NQ ES GC BTC          # the direct test: range vs mirror
python p03_outcomes.py NQ disc                  # same for val, and ES, GC, BTC; slip=2 for robustness
python p03_outcomes.py CL all                   # transfer (CL, 6E, RTY)
python p04_grid.py NQ ES GC BTC
python p05_selection.py
python p06_validation.py
python p07_independent_check.py
python p08_top_in_validation.py
```
The hold-out (2026-06-24 -> 2026-11-17) was never opened for NQ, ES, GC and BTC.
