# Pre-open box breakout backtest (NQ)

## The idea
1. Box = high and low of NQ between 09:00 and 09:30 New York time.
2. After the open, the first candle (1, 2, 3, 5, 10 or 15 min) that closes above the box = long, below = short.
3. Original exit: stop at the other side of the box, target 3R.

On top of that, the grid tests other exits (stops, targets, trailing, step trailing, breakeven,
target + trailing, flat at 12:00) and many filters (EMA trend, cumulative delta windows, VWAP,
gap, overnight range, box size, breakout quality, side...), alone and in pairs.

**Start here: `results/final_report.html` (final rules, evidence, and trading plan).**
Other sessions: `results/sessions_report.html` (China, London and New York opens, candle sizes x targets).
Earlier reports: `results/report.html` (grid search), `results/walk_forward_report.html` (walk-forward).

## Status
1. Grid search (2.5M configs): the original idea has a small edge that held on unseen 2024 data, mostly
   from the shorts. Nothing in the big search beats luck.
2. Walk-forward on a 288-config shortlist: re-optimising every month did WORSE than keeping the original
   idea fixed (+9R vs +37R on the same 2025 days).
3. Hold-out: OPENED on 2026-11-16 (`results/holdout_opened.json`), rules frozen in `results/preregistration.json`.
   154 unseen days: range bars 2025-12-12 -> 2026-03-13, 1 min bars 2026-03-16 -> 2026-04-10
   (the 1 min file has no data from 2026-04-10 to 2026-09-14), NQ_4R_test.txt 2026-08-03 -> 2026-11-13.
   Original idea +0.16R per trade (154 trades), shorts only +0.34R (74 trades): same sign and size as before.
   But the newest part (Aug -> Nov 2026) is slightly negative for shorts. See `results/holdout_*.csv`.
   NQ_4R_test.txt is in NEW YORK time (config.DATA_TIMEZONE_TEST), the other files in Brussels time.
4. Final study on all data merged (643 days): new filters, retest entries and candle-size mixes were searched on
   2024-01 -> 2025-12-11 and the frozen candidates checked on 2025-12-12 -> 2026-11-13. Nothing beat the simple rules.
   FINAL RULES: 5 min, shorts only, stop at box high, target 3R, flat 15:55. 328 trades, +0.30R per trade, t = 3.07.
5. Other opens (step 10-11): China open (09:30 Beijing) has a smaller edge, both sides, 1-4 min candles, 4R+ targets,
   uncorrelated with New York. London open (08:00) has no edge. New York + China at half risk: Sharpe 1.88 -> 2.57.
6. Sierra Chart bot (`sierra_bot/`): C++ ACSIL DLL with a New York study and a China study, x64 and ARM64 builds.
   Its engine gives the same signal as the Python backtest on 100% of days (604 NY, 613 China, 1-min data).
   Install guide and test plan: `sierra_bot/README.md`.
7. Stop management on the final rules (step 12-13): 279 exit rules per session (breakeven, step every X R,
   trailing in R or ATR, candle trailing, half off + runner). Keep the fixed stop. Step every 1R drops New York
   from +0.30R to +0.19R per trade and China from +0.19R to +0.15R. No rule beats today in a way that holds.
   Report: `results/stops_report.html`.
8. Tradeify Select 50K (step 14), rules checked 17 Nov 2026, trades sized exactly like the bot (whole MNQ
   contracts, min 1, max loss $400 NY / $200 China, max 10): with NY $250 + China $125 the evaluation passes on
   the first try about 71% of the time (71% with the real order of the days). Expected value of one account over
   12 months, all fees included, Flex payouts keeping $2,000 above the $50,100 lock: about +$4,800 with the
   historical edge, +$1,800 with half the edge, about $0 with no edge. Tables: `results/prop_firm/`.
9. Risk size and contract (step 15): more risk passes faster but less often. NY $250-$300 (China half) on MNQ
   is the best balance. Minis (NQ) are too coarse for a $2,000 drawdown: pass rate 5-13%. `results/prop_firm/risk_size.csv`.
10. Limit entries and targets by side (step 16-17): limit orders on a pullback are WORSE than market entries. They miss
    the best trades (the winners rarely come back). Signals that close far beyond the box are the best trades.
    New York longs still too weak at any target. Targets stay 3R (NY shorts) and 5R (China). `results/limits_report.html`.
11. Whole contracts and China side (step 18): with whole MNQ contracts you earn about 82-85% of the "ideal" R x budget.
    China shorts made only about $600 in 3 years (t 0.9); China longs carry China's edge. Longs only gives a slightly
    better prop result and a smaller drawdown, but it was NOT confirmed on validation (shorts did better there).
12. Securing profit (step 19-20): 722 exit structures (lock +L R at +T R, ladders, 2 and 3 contracts with their own
    targets). None beats the fixed stop in both periods. "Lock +1R at +2R" saves 18R on 9 trades but cuts 16 winners
    (-32R): New York +0.29R -> +0.24R per trade, and a lower prop firm value. `results/scale_out_report.html`.
13. Does the best R:R converge? (step 21): best target in rolling 2, 3, 4-month windows (step 1 month) vs a noise
    baseline where the best never changes. The window-by-window jumps match the noise baseline. Over all windows,
    the fixed target that loses least is 3R for New York and 5R for China longs (China both sides: flat 4R-8R).
    `results/rr_stability_report.html`.
14. Risk per trade for Tradeify and Bulenox (step 22): NY x China risk grid, China both sides or longs only, Tradeify
    Select 50K, Bulenox 50K Option 1 (real-time trailing incl. open profit) and Option 2 (EOD + daily loss limit).
    Best balance on all three: NY $250 + China longs only $250 (pass 1st try 73-83%, EV over 12 months about
    $6,600-6,800 with the historical edge, $2,600-3,000 with half). `results/prop_risk_report.html`.
15. Evaluation vs funded risk (step 23): Tradeify: keep $250 in both phases. Bulenox Option 2: a bit more in the
    evaluation ($350, cheap retries) and $250 once funded. `results/prop_risk/phase_grid.csv`.

16. Multi-market study (folder `studies/multi/`, report `results/multi_report.html`, 17 Nov 2026). Plan: `reports/NEXT_TESTS_MULTI_MARKETS.md`.
    Pre-registration `results/multi/preregistration.json` (written before any strategy result, dated amendments).
    Time zones checked with the CME 18:00 NY reopen: the 6 files of 1000D_DATA.zip, NQ_4R and NQ_1min are Brussels time,
    ES_4R_100D and NQ_4R_test are New York time. CL, 6E, RTY only start in June / Sept 2026 (inside the hold-out):
    waiting for data. ES_1R has two holes (Jun-Sep 2025, Oct 2025-Mar 2026), filled with ES_4R.
    DATA ERRORS found in the old NQ files: NQ_4R_test is on the illiquid December contract from 2026-08-03 to
    2026-09-11 (300-3000 contracts per NY session instead of ~400,000); NQ_1min has an unadjusted roll at 15:15 NY on
    2024-12-16. Both are excluded in the new study (the old steps 1-23 still use them).
    Code check: the new engine gives the same 289 NY-short trades as the old one (same entry, same R).
    Test 1 (NQ rules unchanged): no transfer to ES, gold or BTC (ES NY shorts -0.00R, t -0.04).
    Tests 2-4 (792 configs x 26 cells, discovery 2024-02-22 -> 2025-08-25): NO cell passes the luck test after the
    Benjamini-Hochberg correction for 38 cells, NQ included. Before correction only NQ NY shorts (p 0.018) and gold
    London longs (p 0.039); gold London longs then loses on validation (-0.12R, t -1.1, information only).
    Tests 5-8, 10, 11: nothing to do (no cell retained). Hold-out (2026-06-24 -> 2026-11-17) still CLOSED for NQ, ES, GC, BTC.
    CL, 6E, RTY (no older data available): tested anyway on Jun/Sep -> Nov 2026 (studies/multi/m10_short_markets.py, EXPLORATORY,
    their hold-out is used up). Nothing: NQ rules do not transfer; 6E boxes (14-17 ticks) are too small for M6E costs;
    RTY NY shorts +0.23R on 30 trades but 'always short' does the same (+0.23R): the market fell, not a breakout edge.

17. Stop = fraction of the box size (studies/multi/m11_box_fraction_stops.py, 19 Nov 2026, exploratory, discovery only):
    stops 0.25 / 0.5 / 0.75 / 1.0 x box from the entry, targets 1-10 x stop. NQ and ES, 3 opens. No cell retained.
    Tighter stops are WORSE: NQ NY shorts 24 % of configs > 0 with a quarter-box stop vs 97 % with a full box.
    On ES the costs kill small stops (quarter box: 3 % > 0 at NY, 0 % in London and China without the min-risk rule).

## Folder structure
```
pre_open_box/
  config.py                 all settings (paths, costs, times, hold-out size)
  scripts/                  the numbered steps below (each one imports scripts/_paths.py first)
  scripts/step01_prepare_data.py     read NQ_4R.txt, Brussels -> New York time, sanity checks
  scripts/step02_run_grid.py         full grid on the research period (hold-out never loaded)
  scripts/step03_null_test.py        is the best config better than luck? (random-direction grids)
  scripts/step04_check_1min.py       extra check on the 1 min file, period BEFORE the range bars
  scripts/step05_report.py           builds results/report.html
  scripts/step06_walk_forward.py     walk-forward on a fixed 288-config shortlist, writes the hold-out plan
  scripts/step07_holdout_test.py     FINAL one-time test on the hold-out (refuses to run twice)
  scripts/step08_study.py            all data merged: discovery grid (10.3M configs) + frozen candidates on validation, null test, PBO
  scripts/step09_final_report.py     final rules, Monte Carlo, sizing, prop firm examples, kill switch -> results/final_report.html
  scripts/step10_sessions.py        same breakout at the China, London and NY opens: 12 candle sizes x 12 targets x stops x sides
  scripts/step11_sessions_report.py drift checks, NY + China combination -> results/sessions_report.html
  scripts/step12_stops.py           final rules with 279 stop managements per session, paired vs today, money, prop firm
  scripts/step13_stops_report.py    builds results/stops_report.html
  scripts/step14_prop_firm.py       Tradeify Select 50K evaluation + Select Flex funded account, block bootstrap, 12 months
  scripts/step15_risk_size.py       same account: risk per trade from $150 to $1,000, micros vs minis
  scripts/step16_limit_entries.py   limit-order entries (10 levels x 4 cancel times) and targets for longs/shorts separately
  scripts/step17_limit_report.py    builds results/limits_report.html
  scripts/step18_china_side_and_sizing.py  whole contracts vs ideal sizing; China longs only vs both sides (R and Tradeify)
  scripts/step19_scale_out.py       staged stops (lock +L at +T), ladders, 2-3 contract scale-outs; validation and Tradeify
  scripts/step20_scale_out_report.py  builds results/scale_out_report.html
  scripts/step21_rr_stability.py    best target in rolling 2/3/4-month windows vs a noise baseline (+ report)
  scripts/step22_prop_risk.py       NY x China risk for Tradeify and Bulenox (Option 1 and 2) (+ report)
  scripts/step23_phase_risk.py      different risk in the evaluation and in the funded account
  pre_open/
    data/        loader.py (Sierra file), candles.py (time candles from range bars, EMA, ATR)
    strategy/    box.py (box and daily context), signals.py (first breakout per day),
                 sessions.py (any market open, in local time, candles anchored at the open)
    features/    filters.py (every filter, computed at the signal time)
    execution/   exits.py (exit models), simulator.py (numba trade simulator),
                 managed_stops.py (breakeven, step, trail in R or ATR, candle trail),
                 limit_entry.py (limit-order entry, fill only on a 1-tick trade-through),
                 staged_stops.py (stop moves in stages: at +T R lock +L R; ladders)
    analysis/prop_rules.py  Bulenox account rules (real-time and EOD trailing, payouts) in numba
    analysis/    grid.py (fast grid with matrix sums), null_test.py, single.py (one config, trade list),
                 walk_forward.py (shortlist, windows, top-k selection), pbo.py (CSCV), money.py (plan tools)
    data/        ... merge.py (all files in one dataset: range bars first, 1 min bars for the gaps)
    pipeline.py  glue code
  tests/test_simulator.py   hand-made price paths to check the exit logic
  tests/test_managed_stops.py  same for the new stop rules
  tests/test_limit_entry.py    same for the limit entries
  sierra_bot/               Sierra Chart bot: src/ (C++), dist/ (x64 + ARM64 DLLs), tests/, build/, README.md
  studies/multi/            multi-market study (run from the project folder, in this order):
    m00_convert_data.py     text exports -> data_cache/multi/raw_*.parquet (file clock, prices in ticks)
    m01_timezones.py        time zone of every file (CME 18:00 NY reopen, open volume jump)
    m02_preregistration.py  writes results/multi/preregistration.json once; --amend "text" adds a dated change
    m03_test0_data.py       test 0: days kept, boxes in ticks, jumps, holidays, ES 1R vs 4R, NQ new vs old signals
    m04_test1_transfer.py   test 1: NQ rules unchanged on every market (+ NQ code check vs the old trades)
    m05_test2_grid.py       test 2: 792 configs per cell, discovery only (results/multi/grid/*.npz)
    m06_test3_overfitting.py  tests 3-4: null test (2000 runs), BH over 38 cells, PBO, choice, drift, placebo, decision
    m07_test4_validation.py test 4: frozen settings on validation (official cells; information for near misses)
    m08_report.py           results/multi_report.html
    m09_test9_holdout.py    test 9: ONE run at the very end (--dry-run = same code on validation days)
  pre_open/multi/           markets.py (contracts, micro costs), data.py (NY-time bars, file merge, data errors),
                            sessions.py (6 opens in local time), engine.py (numba: breakouts, all targets in one walk,
                            ATR), study.py, stats.py (null test, smoothing, BH), design.py (frozen grid and calendar)
  tests/test_multi_engine.py  new engine == old engine on random paths
  studies/nq_fresh/         test of the frozen rules on a new NQ file (NQ_4R_1000D), see its README
  studies/nq_es/            does NQ lead ES (or the reverse)? see its README
  studies/nq_imbalance/     converts NQ_4R_1000D with bid / ask volume (used by single_print and others)
  reports/                  written reports (CONCLUSION_NQ.md, NEXT_TESTS_MULTI_MARKETS.md, REPORT_NQ_ES.md, REPORT_NQ_FRESH.md)
  results/                  outputs (CSV, npz, html reports)
  data_cache/               parquet caches (rebuilt automatically, safe to delete, not in git)
```

## How to run
```
pip install -r requirements.txt
python scripts/step01_prepare_data.py     # ~25 s first time (builds the cache)
python scripts/step02_run_grid.py         # ~20 s
python scripts/step03_null_test.py        # ~35 s
python scripts/step04_check_1min.py       # ~10 s
python scripts/step05_report.py           # ~20 s
python scripts/step06_walk_forward.py     # ~5 s
python scripts/step07_holdout_test.py --dry-run   # code check on research days only
python scripts/step07_holdout_test.py             # the real hold-out test: ONCE (already done)
python scripts/step08_study.py            # ~2-3 min, needs ~4 GB RAM (18M bars)
python scripts/step09_final_report.py     # ~20 s
python scripts/step10_sessions.py        # ~2 min
python scripts/step11_sessions_report.py # ~1 min
python scripts/step12_stops.py           # ~1 min (loads the data)
python scripts/step13_stops_report.py    # ~5 s
python scripts/step14_prop_firm.py       # ~1 min
python scripts/step15_risk_size.py       # ~1 min
python scripts/step16_limit_entries.py   # ~1 min
python scripts/step17_limit_report.py    # ~5 s
python scripts/step18_china_side_and_sizing.py  # ~1 min
python scripts/step19_scale_out.py       # ~1 min
python scripts/step20_scale_out_report.py  # ~5 s
python scripts/step21_rr_stability.py    # ~1 min
python scripts/step22_prop_risk.py       # ~12 min
python scripts/step23_phase_risk.py      # ~1 min
python tests/test_simulator.py
python tests/test_managed_stops.py
python tests/test_limit_entry.py
python tests/test_staged_stops.py
python tests/test_prop_rules.py
python tests/test_multi_engine.py
# multi-market study (~1 min in total): python studies/multi/m00_convert_data.py, then m01 ... m08 in order
# other studies: studies/nq_fresh (n01 ... n09), studies/nq_es (e01 ... e05, l01 ... l04, r01), studies/nq_imbalance (i01)
```
Note: step 8 added 10 new filters (53 in total). Steps 2-5 were run with the first 43; if you re-run them,
the filter set ids in their CSVs will change.
Data files are read from `Quant/Data/NQ_4R.txt` and `Quant/Data/NQ_1min.txt` (see `config.py` and `shared/paths.py`; set `QUANT_DATA` to move them).
`results/grid_all.parquet` and `results/grid_early_1min.parquet` (every config) are not included
because they are big: steps 2 and 4 rebuild them.

## Design choices (why the numbers can be trusted)
- **Time zone.** The files are in Brussels time. They are converted to New York time with real time zone
  rules, so the box is 09:00-09:30 New York also when US and EU change clocks on different dates
  (then the NY open is 14:30 Brussels). Step 1 checks that the big jump in activity is at 09:30 NY.
- **Holidays.** NYSE holidays are removed: NQ trades, but there is no cash open.
- **No look-ahead.** A range bar belongs to the candle where it starts. Entry = open of the next range bar,
  which starts after the candle end. Filters only use data known at the signal time. Rolling values
  (box medians, ADR) only use previous days.
- **Conservative fills.** 1 tick slippage on entry, stop and time exits. 4.5 $ commission (NQ).
  If the stop and the target are touched in the same bar, the stop counts. A bar that opens beyond the
  stop fills at the open. A trailing stop moves only after the bar is closed.
- **One candidate per day.** The first breakout. If a filter rejects it, no trade (we do not wait for
  a second breakout). This keeps the filter test clean and makes the grid fast: each exit is simulated
  once per day, and a filter set is just a mask on the days.
- **Hold-out.** The last 25% of days (2025-12-12 to 2026-03-13) are never used by the grid. Keep it for
  the final test after walk-forward. The 1 min data after 2026-03-13 is also unseen.
- **Data-mining test.** With 2.5 million configs, the best one always looks great. Step 3 measures how
  great it looks by pure luck (coin-flip direction, whole grid re-run 500 times).
- **R units.** Results are in R (initial risk). With a box stop the risk changes every day, so R is the
  fair unit (constant risk per trade).

## Notes
- `data_cache/NQ_4R.txt.zst` is a compressed copy of NQ_4R.txt made to transfer the file. You can delete it.
- The 1 min file gives almost the same results as the range bars on the same days (correlation 0.88),
  so it is a fair stand-in for longer history.

**Next tests (other markets): see `reports/NEXT_TESTS_MULTI_MARKETS.md`. Conclusion on the NQ: `reports/CONCLUSION_NQ.md`.**
