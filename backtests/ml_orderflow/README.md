# ml_orderflow: machine learning on NQ / ES order flow (3 minute trades)

**Idea.** Build order flow features (delta, imbalances, speed, CUSUM events) on range bars,
label each event with what price does in the next 3 minutes, and let a model choose the direction.

**Short answer.** No tradable edge, neither on NQ / MNQ nor on ES / MES.
With a realistic entry (market order 100 ms after the signal), the best NQ setting has t = 0.22 (p = 0.27).
The frozen setting is REJECTED in validation. On ES, no setting is positive.
Important trap found: entering at the open of the next bar (instead of 100 ms later) created a fake edge
that even survived validation. See `reports/REPORT_FINAL.md`, section 2.
Reports (French): `reports/REPORT_STEP1.md`, `reports/REPORT_FINAL.md`, `reports/REPORT_H60.md` (60 min horizon).

## Layout
```
ml_orderflow/
  lib/          common.py (constants, paths), data, events (CUSUM), paths (path table), features, exits, model, evaluate
  scripts/      m01 ... m16, run in order; _paths.py puts lib/ on the import path
  reports/      written reports
  results/      pre-registrations, CSV, JSON
  data_cache/   converted bars, events, features (not in git)
```

## Data
NQ: range bars of 4 ticks from `pre_open_box`. ES: `Data/1000D_DATA.zip` (ES_1R), converted by `m01_convert_es.py`.

## How to run
```
cd scripts
python m01_convert_es.py
python m02_days.py
... then m03 ... m16 in order (see reports/REPORT_FINAL.md for the run times)
```
Set `MLOF_HORIZON=60min` for the 60 minute version. The hold-out was never opened.
