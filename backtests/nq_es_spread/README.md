# nq_es_spread: NQ / ES spread convergence

**Question.** When NQ and ES move apart more than usual, can the convergence be traded after costs?

**Short answer.** No. The spread mean-reverts a little during the session (variance ratio 0.50 at 60 min),
but the mean convergence after a 2-3 sigma gap (0.1 to 0.8 sigma) stays below the break-even (0.3 to 1.8 sigma).
475 200 settings: p = 0.44, no cell passes Benjamini-Hochberg. The 5 settings checked in validation are all REJECTED.
Full report (French): `reports/REPORT_SPREAD.md`.

## Layout
| Folder | Content |
|---|---|
| `scripts/` | numbered scripts, run in order; `_paths.py` = paths, calendar, constants |
| `lib/` | `common.py`, `signals.py` (z, beta, sigma), `sim.py` (numba engine), `groups.py`, `evaluate.py`, `calendars.py` |
| `reports/` | written report |
| `results/` | pre-registration, CSV, JSON |
| `data_cache/` | aligned minute and second series, grid (rebuilt by s01, s02, s04; not in git) |

## Data
Read only, from `../pre_open_box/data_cache/`: `nq_fresh/NQ1000D_ny.parquet`, `multi/ES_ny.parquet`,
`multi/raw_NQ_1min.parquet`, `multi/raw_ES_1R.parquet`, `multi/raw_ES_4R.parquet`.
Also uses `pre_open_box/config.py` (NYSE holidays) and `pre_open/multi/sessions.py`.

## How to run
| Script | Role |
|---|---|
| `s01_levels.py` | true NQ and ES levels (roll offsets) |
| `s02_align.py` | common days, minute and second grids |
| `s03_descriptive.py` | descriptive part (discovery) |
| `s04_grid.py R1 R5 R15` | grid + random test, per horizon (run again with the other horizons) |
| `s05_selection.py` | BH, Deflated Sharpe, frozen selection (running it again rewrites the freeze time) |
| `s06_validation.py` | validation, for information |
| `s07_robustness.py` | delays, legs, 2 ticks, rounding, points |
| `s08_independent_check.py` | recode by hand, trade by trade |
