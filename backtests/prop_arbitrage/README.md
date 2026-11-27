# prop_arbitrage: LucidFlex 50K prop firm "arbitrage" (5 accounts, strategies A and B)

**Question.** Is there an edge in a 30 min pre-open box breakout (A) or a 15 min opening range breakout (B)
on 5 low-correlated accounts (NQ New York, NQ China, GC New York, CL, GC Asia)? And is buying LucidFlex 50K
evaluations a positive EV bet?

**Short answer.**
1. Neither strategy has an edge. No cell out of 72 passes Benjamini-Hochberg.
2. The EV per evaluation comes from the RULES, not from the strategy: about +115 to +230 $ per evaluation
   (random direction, costs kept). The real signal does not beat 200 random strategies on the same days.
3. If evaluations are bought, treat it as a positive EV lottery (start with NQ New York, 1 NQ, budget 20-30 evaluations).
Reports (French): `reports/REPORT_PROP_ARBITRAGE.md`, `reports/REPORT_DLL.md` (daily loss limit, optimisation),
`reports/REPORT_P12_FUNDED.md` (funded policy), `reports/SUMMARY_LUCID_BOT.md` (bot design notes).

## Layout
```
prop_arbitrage/
  lib/            config, accounts, sessions, signals, bracket engine, Lucid rules (only source of truth),
                  Monte Carlo v1 / v2 / v3, policy, grid, evaluate, contracts
  scripts/        p00a ... p12b (each script puts prop_arbitrage/ on the import path)
  sierra_bot/     Sierra Chart bots that trade the frozen policy (LucidBots, BulenoxBots), see its README
  reports/        written reports
  results/        pre-registration, selection, policies, CSV
  data_cache/     1 s parquet files, trade books (not in git)
```

## Data
`Quant/Data/Data_1S.zip` (Sierra Chart 1 second exports of NQ, ES, GC, CL, NG). The zip is never extracted on disk.

## How to run
```
python3 scripts/p00a_convert.py            # 1 s zip -> parquet (once)
python3 scripts/p00b_inventory_checks.py   # data inventory checks
python3 scripts/p01_test_engine.py         # engine tests on made-up prices
python3 scripts/p02_signals_and_paths.py   # days, signals, trade paths
python3 scripts/p03_preregistration.py     # pre-registration (never written twice)
python3 scripts/p04_edge_discovery.py      # edge in discovery + selection.json
cd scripts && python3 p05_validation.py && cd ..
python3 scripts/p06_montecarlo.py          # then p06b, p06c
python3 scripts/p07_portfolio.py
python3 scripts/p08_independent_recode.py
python3 scripts/p09a_test_v2.py            # then p09, p09b, p10, p11, p12a, p12, p12b
```
The hold-out (2026-05-12 -> 2026-11-25) was never computed.
