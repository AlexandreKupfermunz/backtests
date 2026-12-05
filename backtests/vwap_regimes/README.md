# vwap_regimes: buyer / seller VWAP and bull / bear / range regimes on the NQ

**Question.** Do the buyer VWAP and the seller VWAP, their gap (delta = buyer VWAP - seller VWAP) and the change of this
delta add information to predict the next 15 minutes of the NQ, on top of simple features?

**Short answer.** Almost nothing, and nothing on the direction. Adding the delta improves the log-loss by 0.09 %
(discovery) to 0.19 % (validation), and all of that gain is about "range or trend", not about bull or bear.
The delta looks more like a measure of a calm market. Nothing tradable.
Full report (French): `reports/REPORT_VWAP_REGIMES.md`.

## Layout
```
vwap_regimes/
  lib/          data (1 s grids per day), features (VWAPs, deltas, labels), models (LightGBM, logit), evaluate
  scripts/      r01 ... r08; _paths.py puts vwap_regimes/ on the import path and makes it the working folder
  reports/      written report
  results/      pre-registration, CSV
  data_cache/   1 s grids, dataset, predictions (not in git)
```

## How to run
```
python scripts/r01_convert.py Quant/Data/Data_1S/NQ_1S_1000D.txt data_cache/nq_1s_ny.npz
python scripts/r02_build.py data_cache/nq_1s_ny.npz
python scripts/r03_univariate.py
python scripts/r04_walkforward.py
python scripts/r05_analyse_wf.py
python scripts/r06_validation.py
python scripts/r07_validation_subproblems.py
python scripts/r08_recode_check.py
```
Relative file arguments of r02 ... r08 are read from the `vwap_regimes/` folder.
Calendar: discovery 2024-03-04 -> 2025-08-25, validation 2025-08-26 -> 2026-06-23, hold-out never opened.
