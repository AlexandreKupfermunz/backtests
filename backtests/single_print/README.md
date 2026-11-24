# single_print: single print levels (Market Profile TPO) on the NQ

**Idea.** When price comes back to a level of a single print (SP) of a past session, take a trade
**against** the move (price comes down to the level: long; it goes up to it: short).

**Short answer.** No. Single print levels give no edge, neither before nor after costs.
Every level (HIGH, LOW, MID, POC, IMB) in every direction loses the same as a placebo level (the same SP shifted at random).
4 830 settings: 0 with t > 2, real or placebo. Even without costs, at the very first touch, price does not bounce
more often than elsewhere (48.6 % vs 48.3 %). The age of the SP changes nothing.
Full report (French): `reports/REPORT_SINGLE_PRINT_NQ.md`. Generated tables: `results/report_single_prints.md`.

## How to run
```bash
cd single_print
python scripts/s01_build.py                # data -> SPs -> fills (about 1-2 min)
python scripts/s03_independent_check.py    # recode by hand: must print 0 different
python scripts/s02_analyse.py              # tables + report
python scripts/s04_first_touch.py          # first touch, no costs, real vs placebo
```
By default the data comes from the cache `pre_open_box/data_cache/nq_imbalance` (`SOURCE` in `config.py`).
`SOURCE = "sierra_txt"` reads `RAW_FILE` (`Quant/Data/NQ_4R.txt`, Sierra export, Brussels time) instead,
or give a path: `python scripts/s01_build.py path/to/file.txt`.

Variants: `SP_PROFILE_MODE=RTH SP_RESULTS=results/rth` and `SP_ROW_TICKS=20 SP_RESULTS=results/row5pts`.

Test without real data:
```bash
python tests/make_synthetic.py tests/synthetic_NQ.txt 40
python tests/test_tpo.py
python scripts/s01_build.py tests/synthetic_NQ.txt
```

## Layout
```
single_print/
  config.py                  all the settings
  lib/
    data_loader.py           Sierra export -> parquet cache
    sessions.py              Globex sessions (18:00-17:00 New York), 30 min letters
    tpo.py                   TPO profile, SP detection, HIGH/LOW/MID/POC/IMB levels
    engine.py                price path, touches/fills, path table, trailing (numba)
    exits.py                 all the tested exits
    pipeline.py              runs the steps
    stats.py                 daily t, time blocks
  scripts/                   s01 ... s04
  tests/                     synthetic data + TPO profile test
  reports/                   written report
  results/                   outputs (results/rth and results/row5pts for the variants)
  data_cache/                parquet cache of the bars (not in git)
```

## Definitions
- **Session.** 18:00 -> 17:00 New York time. The SP is computed at the close and becomes active the next session
  (the Friday SP is there on Monday before the open). Kept for 60 sessions.
- **Single print.** A run of prices touched by one 30 min letter only, tails at the extremes excluded, at least 4 ticks.
- **Entry.** Limit order at the level, filled if price trades 1 tick through it. The level re-arms after price moves 16 ticks away.
- **Calendar.** Discovery 60 %, validation 20 %, hold-out 20 % never computed.
