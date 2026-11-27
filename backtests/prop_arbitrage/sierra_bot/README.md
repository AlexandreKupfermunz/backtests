# LucidBots: 4 Sierra Chart bots for LucidFlex 50K

| Study | Product | Open | Cut | Contracts EVAL / P1 / P2 |
|---|---|---|---|---|
| Lucid NQ_US | NQ (P2: MNQ) | 09:30 New York | 15:55 New York | 1 / 1 / 1 |
| Lucid NQ_ASIA | NQ (P2: MNQ) | 09:30 Shanghai | 08:45 Brussels | 4 / 4 / 4 |
| Lucid GC_US | GC (P2: MGC) | 08:20 New York | 15:55 New York | 2 / 2 / 2 |
| Lucid GC_ASIA | GC (P2: MGC) | 09:00 Shanghai | 08:45 Brussels | 2 / 2 / 4 |

Hours, sizes and brackets are written in the code (section 1 of `src/LucidBots.cpp`).
They are the backtest values (`results/policy_final.json`). Nothing to set by hand.
Bulenox version: see `README_BULENOX.md`.

## 1. Files
- `src/LucidBots.cpp`: the 4 bots (one file, one DLL).
- `src/lucid_core.h`: dates, time zones, holidays, bracket computation. Tested against the backtest.
- `src/BulenoxBots.cpp`, `src/bulenox_rules.h`: the Bulenox version.
- `tests/`: tests of `lucid_core.h` and `bulenox_rules.h`, `compare_replay.py`, a mock `sierrachart.h` to check the syntax on Linux.
- `tools/make_single_file.py`: builds `build/<Bot>.cpp` (one file with the headers pasted in) for the Remote Build.
- `old/LucidBot_v1.cpp`: the old version (not in git, do not use).

Tests on Linux:
```
cd tests
g++ -std=c++17 -O2 -I../src test_core.cpp -o test_core && ./test_core
g++ -std=c++17 -O2 -I../src test_bulenox.cpp -o test_bulenox && ./test_bulenox
```

## 2. Install (once)
1. Run `python3 tools/make_single_file.py`, then copy **one file**, `build/LucidBots.cpp`, into `C:\SierraChart\ACS_Source\`.
   The Remote Build only sends the .cpp to the server, not `lucid_core.h`: this file already contains it.
2. If the old `LucidBot.cpp` is still in `ACS_Source`, delete it and remove the old study from your charts.
3. Sierra: **Analysis > Build Custom Studies DLL** > `LucidBots.cpp` > **Build > Remote Build - Standard**.

## 3. One chart per bot
| Chart setting | Value |
|---|---|
| Symbol | The current contract (e.g. `NQZ26-CME`, `GCG27-COMEX`). In FUNDED_P2: the micro (`MNQ...`, `MGC...`) |
| Bars | 5 minutes |
| Time zone | New York (Chart Settings **and** Global Settings) |
| Session | 24 h |
| Trade Account | The Lucid account of this bot |
| Auto trading | On, globally and on the chart |

Then **Analysis > Studies > Add Custom Study > LucidBots > Lucid NQ_US** (or one of the other 3).

## 4. The 11 study settings
| # | Setting | Default | What it does |
|---|---|---|---|
| 1 | Bot active | No | Yes = the bot can trade. No = it only watches. |
| 2 | Real orders | No | No = simulation or Replay. Yes = real orders at Lucid. |
| 3 | Lucid phase | EVAL | EVAL, FUNDED_P1, FUNDED_P2 or STOP (STOP = no more trading). |
| 4 | Lucid balance | 50 000 | The balance shown by Lucid. |
| 5 | Lucid floor | 48 000 | The drawdown floor shown by Lucid. |
| 6 | Mini commission per side | NQ 1.75 / GC 2.30 | Change it if Lucid changes its fees. |
| 7 | Micro commission per side | MNQ 0.50 / MGC 0.80 | Same, for phase 2. |
| 8 | Daily Loss Limit | 1 200 | 0 = account without DLL. |
| 9 | Buffer below the DLL | 100 | The max loss of a trade stays 100 $ below the DLL. |
| 10 | ntfy topic | empty | To get the morning report on your phone. |
| 11 | Heartbeat URL | empty | healthchecks.io ping URL: warns you if the chart stops. |

Simple rule for 3, 4 and 5: as soon as you change the phase, the balance or the floor, the bot takes these values
and starts from there. Between two corrections, it updates its balance and floor by itself after each trade.

## 5. What the bot does every day
1. Box = high and low of the 6 bars of 5 min before the open (drawn in blue).
2. First 5 min bar that closes outside the box, at the latest 2 h after the open: market entry with stop and target attached.
3. Stop and target (backtest formula):
   - risk = min(balance - floor - 50, risk of the phase, DLL - buffer);
   - EVAL: risk 1 100 $, target 1 200 $;
   - FUNDED_P1: risk 1 100 $, target = everything missing to reach +5 100 $;
   - FUNDED_P2: risk 300 $, target 300 $ (micros).
4. Cut at the planned time if nothing is hit. Only one trade per day.
5. After the trade: new estimated balance and floor.

The bot **blocks itself** (line 5 of the text, in orange) when:
- the eval is passed: set phase FUNDED_P1, the new account, balance 50 000, floor 48 000;
- phase 1 is passed: set FUNDED_P2 and move the chart to the micro;
- the account is broken: new eval, phase EVAL, balance 50 000, floor 48 000;
- the P&L could not be read: set the Lucid balance and floor again.

Safety: no trade if the chart is not on 5 min bars, not in New York time, not on the right symbol (mini or micro
depending on the phase), or if a position already exists. Position without a stop for 15 s: exit at market.
Cut: the bot tries again every 5 s until it is flat. No anti-hedging needed: the US and Asia sessions of one product never overlap.

## 6. Text on the chart
```
Lucid NQ_US | EVAL | SIMULATION | Balance 50000 $ | Floor 48000 $
Box 09:00-09:30 | Limit 11:30 | Cut 15:55 (NY time)
1 contract(s) | stop 218 ticks (max loss 1098 $) | target 240 ticks (gain 1196 $)
State: waiting for the signal
Ready to trade
```
Builds made before the translation show the same lines in French, and their CSV logs use French event names
(`ENTREE ENVOYEE`, `PAS DE TRADE`); `tests/compare_replay.py` reads both.

## 7. Replay test
**Always use dates BEFORE 12 May 2026** (after that, it is the hold-out).
1. **Trade > Trade Simulation Mode = On.** Setting 2 (Real orders) = No, setting 1 = Yes.
2. **Chart > Replay Chart**: start for example on 3 March 2025 at 08:00 NY, speed 60x at most.
3. In Replay, the bot uses a separate state file (`state_NQ_US_REPLAY.txt`): your real state is never touched.
4. Check: blue box, stop 218 ticks and target 240 ticks (NQ_US), entry at the first close outside the box, cut at 15:55.
5. After 5 to 10 days:
   ```
   python3 sierra_bot/tests/compare_replay.py "C:/SierraChart/Data/LucidBot/log_NQ_US_REPLAY.csv" NQ_US
   ```
   The side and time of every entry must be the same as in the backtest.
6. Close and restart Sierra during a trade: the bot must find its trade again without entering a second time.
7. Test NQ_ASIA too: box 20:00-20:30 NY in winter, cut 02:45 NY.

## 8. Morning routine (10-12 h Brussels)
1. Read the 4 "Lucid ..." notifications (one per bot).
2. If a balance differs from the Lucid dashboard: fix settings 4 and 5.
3. If a notification says BLOCKED: do what the reason asks (section 5).
4. Payouts: check the eligibility on Lucid. After a payout, enter the new balance and the floor (50 100).
5. Roll: when the contract changes (NQ: March, June, September, December; GC: every 2 months), change the chart symbol.

## 9. ACSIL calls to check at the first build
The real `sierrachart.h` is not available here. If one of these names does not compile, check the ACSIL docs:
`GetDateTimeYMDHMS`, `SetDateTimeYMDHMS`, `IsReplayRunning`, `LatestDateTimeForLastBar`, `GetOrderByIndex`,
`OrderStatusCode`, `OrderTypeAsInt`, `GetOrderFillArraySize`, `GetOrderFillEntry`, `s_SCOrderFillData`, `MakeHTTPRequest`.
