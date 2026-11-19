# nq_footprint / midday: imbalances and speed between 11:00 and 14:00 (New York)

**Question.** When a 2 min candle has many diagonal imbalances and price moves fast, can we make money by
following the move (or by fading it)?

**Short answer.** No, nothing beats chance after costs. 137 532 settings: 36 have t > 2, chance gives 98 (p = 0.88).
The 3 best discovery settings all lose in validation. Hand recode: 153 trades out of 153 identical.
Full report (French): `reports/REPORT_MIDDAY.md`.

## Layout
```
studies/midday/
  scripts/   m01 ... m08, m_signals.py (signals), _mpaths.py (paths; also imports ../../scripts/_paths.py)
  reports/   written report
  results/   pre-registration, thresholds, CSV
```
Big files go to `nq_footprint/data_cache/midday/`.

## Data
- `nq_footprint/data_cache/nq_candles.npz` (2 min candles and footprints, step f03).
- `nq_es_spread/data_cache/seconds_NQ.npz` and `minutes.npz` (second grid used for the trade paths).

## How to run
```
cd scripts
python m01_engine_check.py 2 1      # second engine vs the bars
python m02_features.py              # measures and frozen thresholds
python m03_outcomes.py disc         # then val, delay=2, delay=5, slip=2
python m04_grid.py
python m05_selection.py
python m06_validation.py
python m07_forward_moves.py
python m08_independent_check.py
```
The hold-out (2026-06-24 -> 2026-11-17) was never opened.
