# trend_noise_band: trend + noise band day trading strategy (NQ, ES)

**Idea.** Rules shared by a member of a trading community (WiseQuant rebuild), on 5 min bars:
rising SMA(16), close above the high of the last 8 bars, Kaufman efficiency ratio > 0.40, and price outside
the "noise band" of Zarattini et al. Stop 2 ATR, trailing 3.5 ATR, flat at 15:55. Shorts are the mirror.

**Short answer.** On NQ (Mar 2024 -> Nov 2026) the rebuild holds: +127.9R on 396 trades, t = 3.63, and it passes
the random direction and random time tests. On ES it is not different from chance.
But almost all the gain comes from the entries between 09:40 and 09:55, and the full rule FAILED on 6 new months
of older data (see `../tick_zones`, -12.6R on 85 trades). Only the 09:40-09:55 version is still alive: paper trade it.
Full report (French): `reports/REPORT_TREND_NOISE_BAND_NQ.md`.

## Layout
```
trend_noise_band/
  config.py      paths, markets, base rules, grid
  lib/           data (1 s -> 5 min bars), indicators (SMA, ER, ATR, noise band), engine, stats, round2
  scripts/       s01 ... s06 (each script puts trend_noise_band/ on the import path)
  reports/       written report
  results/       NQ/ and ES/ tables, round2/
  data_cache/    5 min bars (not in git)
```

## Data
Sierra Chart 1 second exports `Quant/Data/Data_1S/NQ_1S_1000D.txt` and `ES_1S_1000D.txt`, Brussels time,
converted to New York time (`s01_build_bars.py` checks that the volume jump is at 09:30 NY).

## How to run
```
python scripts/s01_build_bars.py
python scripts/s02_run_all.py
python scripts/s03_recode_check.py
python scripts/s04_preregistration.py
python scripts/s05_round2.py
python scripts/s06_recode_mr.py
```
