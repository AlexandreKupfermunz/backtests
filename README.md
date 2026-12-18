# Quant backtests (NQ, ES and other futures)

Personal research on intraday futures strategies, mostly on the E-mini Nasdaq (NQ / MNQ).
Each folder in `backtests/` is one idea, tested the same way: rules written before the results,
a discovery period to search, a validation period to check, and a hold-out that is opened at most once.

Almost every idea fails. That is the point of the repo: each study says clearly what was tested, how, and why it
does or does not work after costs.

## Results at a glance

| Backtest | Idea | Verdict |
|---|---|---|
| [`pre_open_box`](backtests/pre_open_box) | Breakout of the 09:00-09:30 box (New York), plus China / London opens, multi-market study, Sierra Chart bot | Small edge on NQ NY shorts (+0.30R, t 3.07), **not proven** by the strict random test; fades on new data |
| [`box_us_open`](backtests/box_us_open) | Same box on ES / NQ, mini and micro, with prop firm rules | No strategy edge; small EV only from Tradeify Miami V2 rules |
| [`prop_arbitrage`](backtests/prop_arbitrage) | Pre-open box vs 15 min opening range on 5 LucidFlex 50K accounts, Monte Carlo of the rules, Sierra bots | No strategy edge; +115 to +230 $ EV per evaluation comes from the rules |
| [`nq_es_spread`](backtests/nq_es_spread) | NQ / ES spread convergence | No (p = 0.44) |
| [`nq_footprint`](backtests/nq_footprint) | "Blocking" footprint: POC in the wick, value area below the middle (+ midday imbalances study) | No (p = 0.47; midday p = 0.88) |
| [`previous_range`](backtests/previous_range) | Price comes back to the range of an older open | No: touched as often as the mirror level (37.2 % vs 37.2 %) |
| [`single_print`](backtests/single_print) | Single print levels (TPO) as support / resistance | No: same as placebo levels, even without costs |
| [`volume_gap`](backtests/volume_gap) | Footprint volume gaps, limit order in the gap | No (p = 0.32) |
| [`stacked_imbalances`](backtests/stacked_imbalances) | Stacks of diagonal imbalances as contrarian levels | No: price tends to go through the stack |
| [`ml_orderflow`](backtests/ml_orderflow) | Machine learning on order flow, 3 min trades | No; a fake edge came from an unrealistic entry price |
| [`vwap_regimes`](backtests/vwap_regimes) | Buyer / seller VWAP and bull / bear / range regimes | Almost no information, none on direction |
| [`trend_noise_band`](backtests/trend_noise_band) | SMA + breakout + efficiency ratio + noise band (community rules) | Strong on Mar 2024 -> Nov 2026 (t 3.63), but **fails on 6 new older months**; only 09:40-09:55 entries still alive |
| [`leg_fibo`](backtests/leg_fibo) | Fibonacci 62-79 % retracement of a leg + volume profile of the leg | No (p = 0.44) |
| [`tick_zones`](backtests/tick_zones) | Reaction zones with tick data: round numbers, previous day levels, absorption, options; convexity | No level beats placebo levels; size is predictable, direction is not |

Lessons learned across all studies: see the end of this file.

## Common layout

Every backtest uses the same structure (a folder only exists when the study needs it):

```
backtests/<name>/
  README.md        idea, data, short answer, how to run
  config.py        settings (some studies keep them in scripts/_paths.py instead)
  lib/             code shared by the scripts of the study
  scripts/         numbered steps, run in order; scripts/_paths.py sets the import path and folders
  tests/           unit tests
  studies/         follow-up studies built on the same code, each with its own README
  tools/           C / C++ helpers (converters, engines)
  sierra_bot/      Sierra Chart (ACSIL) bots that trade the frozen rules
  reports/         written reports (most of them are in French)
  results/         small outputs tracked in git (CSV, JSON, PNG, HTML)
  data_cache/      big or rebuildable files, never in git
```

Shared code lives in `shared/` (only paths, no strategy logic).

## Data

Raw data is not in the repo. By default it is read from the folder next to this repo:

```
Quant/
  Data/          Sierra Chart exports (NQ_4R.txt, NQ_1min.txt, 1000D_DATA.zip, Data_1S.zip, NQ_20230904_20261217.zip, ...)
  Databendo/     Databento files (options definitions)
  Backtests/     this repo
```

Set `QUANT_DATA` (and `QUANT_DATABENTO`) to use another folder. Several studies reuse the converted caches of
an earlier study (for example `pre_open_box/data_cache` or `nq_footprint/data_cache`): each README says which
one to run first.

## Setup

```
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## The common method

- **Pre-registration** before any result (`results/preregistration.json`). Every change = a dated amendment, written before looking.
- **Three periods**: discovery 2024-02-26 -> 2025-08-25, validation 2025-08-26 -> 2026-06-23, hold-out 2026-06-24 -> end.
- **Random test**: 2 000 draws, one coin per day flips the direction of every setting on that day. The best t and the number
  of settings with t > 2 are compared with chance.
- **Benjamini-Hochberg** over the cells, **smoothed t** with the neighbour settings, **stability** (3 blocks out of 4 positive),
  and an **independent recode by hand** of the best setting.
- **Micro costs**: 1 tick of slippage per market or stop order, 1.50 $ round-trip commission per micro.
- Verdicts: CONFIRMED (mean > 0, t > 2, beats the reference), WATCH, REJECTED.

## Lessons learned

1. **Micro costs kill small edges.** 1 tick + 1.50 $ is about 1 NQ point per round trip on MNQ.
2. **The periods were bullish.** One-sided "winners" are often just drift: always compare with being long / short at the same time without a signal.
3. **Data traps**: adjusted prices, wrong contract month, time zones, unadjusted rolls, missing weeks.
4. **Range bars**: the exact price inside a bar is unknown. Always fill at the next bar, never at a past price.
5. **Win rates mislead**: "62 % follow" means nothing without the mean gain and the random walk reference.
6. **Small target, big stop = fake good t.** A 0.5 ATR target with a 3 ATR stop wins ~86 % of the time by pure geometry.
7. **A footprint rebuilt from 4 tick bars** is fine for the POC, the value area and the delta, poor for imbalances.
8. **A signal that works in both directions is not a signal.** It is the trend of the period.
9. **"Price often comes back to X" proves nothing without the mirror level.**
10. **A prop firm can have a positive EV without any strategy edge** (static drawdown, fast payouts, no consistency rule).
    It is not an arbitrage: small EV, large variance, few accounts allowed.
11. **Entry timing can create a fake edge.** Entering at the open of the next bar instead of a realistic delay made an ML model look profitable.

An older, more detailed summary (French) is in `docs/GLOBAL_SUMMARY_FR.md`.
