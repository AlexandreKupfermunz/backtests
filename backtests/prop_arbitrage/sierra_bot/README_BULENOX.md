# BulenoxBots: 4 Sierra Chart bots for Bulenox 50K EOD (Option 2)

Same signal and same engine as `LucidBots.cpp`. Only the rules and the sizes change.

| Study | Product | Open | Cut | Contracts EVAL / MASTER |
|---|---|---|---|---|
| Bulenox NQ_US | NQ | 09:30 New York | 15:55 New York | 1 / 1 |
| Bulenox NQ_ASIA | NQ | 09:30 Shanghai | 08:45 Brussels | 2 / 1 |
| Bulenox GC_US | GC | 08:20 New York | 15:55 New York | 2 / 1 |
| Bulenox GC_ASIA | GC | 09:00 Shanghai | 08:45 Brussels | 2 / 1 |

Brackets (`prop_ev` model, without edge, NOT yet backtested on this data):
- EVAL: risk 1 000 $ (DLL 1 100 - buffer 100), target = what is missing to reach +3 000 $.
- MASTER: risk 600 $, target 600 $.

Examples at the start: NQ_US EVAL stop 197 / target 602 ticks; NQ_ASIA EVAL 97 / 302; GC EVAL 48 / 151;
MASTER 1 NQ 117 / 121; MASTER 1 GC 58 / 60.

## Files
- `src/BulenoxBots.cpp`: the 4 bots. `src/bulenox_rules.h`: Bulenox rules (tested).
- Dates, time zones and sessions come from `src/lucid_core.h` (unchanged).
- `tests/test_bulenox.cpp`: `g++ -std=c++17 -O2 -I../src test_bulenox.cpp -o test_bulenox && ./test_bulenox`
- `build/BulenoxBots.cpp`: single file for the Remote Build (`python3 tools/make_single_file.py`).
- State files: `<Data>\BulenoxBot\state_BULENOX_<BOT>.txt`, log `log_BULENOX_<BOT>.csv`.
  No conflict with the Lucid bots (other folder, other names).

## Install
1. Copy `build/BulenoxBots.cpp` into `C:\SierraChart\ACS_Source\` (next to `LucidBots.cpp`).
2. Analysis > Build Custom Studies DLL > `BulenoxBots.cpp` > Remote Build. It is a 2nd DLL, separate from Lucid.
3. One chart per bot: current mini contract, 5 min, New York time, 24 h session,
   Trade Account = the Bulenox account, auto trading ON.
4. Add Custom Study > BulenoxBots > Bulenox <BOT>.

## The 10 settings
| # | Setting | Default |
|---|---|---|
| 1 | Bot active | No |
| 2 | Real orders | No |
| 3 | Bulenox phase (EVAL, MASTER, STOP) | EVAL |
| 4 | Bulenox balance | 50 000 |
| 5 | Bulenox floor | 47 500 |
| 6 | Commission per side | NQ 2.87 / GC 3.14 |
| 7 | Daily Loss Limit | 1 100 |
| 8 | Buffer below the DLL | 100 |
| 9 | ntfy topic | empty |
| 10 | Heartbeat URL | empty |

The floor: in EVAL it always trails (highest close - 2 500). In MASTER it locks at 50 100 $ from a close at 52 600 $,
and the DLL disappears. The bot handles it alone. If you enter a floor of 50 100 in MASTER, the bot treats it as locked.

The bot blocks itself when: the eval is passed, the account is broken, the P&L cannot be read,
or there are too many contracts for the scaling plan (impossible with these sizes).

## Account management
1. Eval broken: reset while the 30 days are not over. Settings: EVAL, 50 000, 47 500.
2. Eval passed: pay the Master activation (7 days max), cancel the qualification subscription,
   chart on the Master account, settings MASTER, 50 000, 47 500.
3. Master payout (rules from third-party sites, to confirm on the Bulenox dashboard): 10 trading days,
   balance >= 53 600 $ (52 600 reserve + 1 000 minimum), best day <= 40 % of the profit, max 1 500 $ for the
   first 3. Phase = STOP, request, wait for the payment, enter the new balance and the floor 50 100, set MASTER again.
4. Master broken: the account is closed (no reset). New qualification.
5. After 3 payouts: Funded account (other rules). The bot is not built for it.

## Before going live
- Confirm in writing with Bulenox whether Sierra Chart + an ACSIL study on Rithmic counts as a "third-party API" (100 $ / month).
- Non-professional Rithmic status.
- Replay before 12 May 2026, then real-time simulation.
