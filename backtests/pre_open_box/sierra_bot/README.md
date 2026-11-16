# Pre-Open Box Bot for Sierra Chart

This folder turns the backtested rules into a Sierra Chart trading bot (ACSIL custom study DLL).
One DLL holds two studies: **New York** and **China**.

## What is in this folder

| Path | What it is |
|---|---|
| `src/PreOpenBoxBot.cpp` | The full source code. One file, so Sierra's Remote Build can compile it. |
| `dist/PreOpenBoxBot_64.dll` | Prebuilt DLL for **x64** Sierra Chart (`SierraChart_64.exe`). |
| `dist/PreOpenBoxBot_ARM64.dll` | Prebuilt DLL for **ARM64** Sierra Chart (`SierraChart_ARM64.exe`, for example Windows on ARM in Parallels on a Mac). |
| `tests/engine_replay.cpp` | Runs the bot's engine outside Sierra. 58 unit tests (`--selftest`). |
| `tests/compare_with_python.py` | Compares the bot's signals with the Python backtest on the same 1-min data. |
| `tests/results/` | Comparison results and recent reference signals for your replay test. |
| `build/build_dlls.sh` | How the two DLLs were built (Linux cross-compilation). |

## The rules the bot follows

All times are New York time (the chart clock).

| | New York study | China study |
|---|---|---|
| Box | high/low of 1-min bars 09:00 to 09:30 | high/low 09:00 to 09:30 **Beijing** = 21:00 to 21:30 NY (US summer time) or 20:00 to 20:30 NY (US winter time), the evening before |
| Candles | 5 min, starting 09:30 | 2 min, starting at the Beijing open |
| Signal | first candle that **closes** above the box high or below the box low. Only the first one of the session counts. | same |
| Side | **shorts only**. If the first breakout is up, no trade that day. | both sides |
| Stop | other side of the box (box high for a short) | other side of the box |
| Target | 3 R, R measured from the real fill price | 5 R |
| Last signal | candle must close by 15:00 | by 14:00 Beijing (01:00 or 02:00 NY) |
| Exit | flat at 15:55 (13:10 on early-close days, last signal 13:00) | flat at 14:55 Beijing (01:55 or 02:55 NY) |
| Days | Monday to Friday, NYSE holidays skipped | Beijing Monday to Friday |
| Default risk | $250 per trade | $125 per trade (half risk) |

Order flow for one trade:
1. The breakout candle closes. On the next bar the bot sends a **market order** with an attached stop and target (OCO).
2. Size: see "Position size" below (fixed number of contracts, or a risk budget in dollars).
3. When the entry is filled, the bot moves the stop exactly onto the box and the target to fill +/- R x risk. (Sierra keeps the bracket offsets from the fill, so without this step a 1-tick slippage would move the stop by 1 tick.)
4. At the flat time it calls Flatten and Cancel All Orders.

## Requirements

- **Sierra Chart 2969 or newer.** The DLL was built with the official ACSIL headers of version 2985 (SC_DLL_VERSION 2969). Older versions refuse to load it. Update with Help >> Download Archives.
- Use the DLL that matches the program you run:
  - `SierraChart_64.exe` needs `PreOpenBoxBot_64.dll`
  - `SierraChart_ARM64.exe` needs `PreOpenBoxBot_ARM64.dll`
  - If you are not sure, put both files in the Data folder. Sierra only loads the one for its own type.

## Install

### Option A: prebuilt DLL
1. Find your Data Files Folder: Global Settings >> General Settings >> Paths. Usually `C:\SierraChart\Data`.
2. Copy the DLL (or both DLLs) into that folder.
3. Restart Sierra Chart.
4. Open the chart (see setup below). Analysis >> Studies >> Add Custom Study >> **Pre-Open Box Bot** >> add **Pre-Open Box Bot - New York** and/or **Pre-Open Box Bot - China**.

### Option B: build it inside Sierra Chart (use this if Option A does not show the study)
1. Copy `src/PreOpenBoxBot.cpp` into `C:\SierraChart\ACS_Source`.
2. Analysis >> Build Custom Studies DLL >> Select Files >> `PreOpenBoxBot.cpp` >> Build >> **Remote Build**.
3. Sierra compiles it on its server for the exact version and CPU type you run, and writes the DLL with the right name.
4. Add the study as in step 4 above.

## Position size

Choose it with **Sizing Mode** in the study settings.

**Risk Per Trade (min 1 contract)** (default). The bot sizes each trade so the loss at the stop is close to your budget:
contracts = floor(Risk Per Trade $ / (stop distance in points x $ per point)), at least 1, at most Maximum Contracts.
Examples, New York on MNQ with $250:

| Stop distance | Loss per MNQ | Contracts | Loss at the stop |
|---|---|---|---|
| 35 pts | $70 | 3 | $210 |
| 70 pts | $140 | 1 | $140 |
| 150 pts | $300 | 1 (minimum) | $300 |
| 210 pts | $420 | 0, above the $400 cap: skipped | $0 |

**Fixed Contracts.** Always the number in "Fixed Contracts". The loss at the stop changes with the box size every day.

**Max Loss Per Trade $** works in both modes. If the loss at the stop would be above it, the bot lowers the size. If even 1 contract is above it, the trade is skipped. 0 = no cap.

On the 328 New York backtest trades with MNQ:

| Sizing | Trades taken | Total | Max drawdown | Worst loss |
|---|---|---|---|---|
| Risk $250, min 1, cap $400 (default) | 324 | $20,619 | -$3,941 | -$344 |
| Risk $250, min 1, no cap | 328 | $21,461 | -$3,941 | -$524 |
| Fixed 1 MNQ, cap $400 | 324 | $16,419 | -$3,093 | -$344 |
| Old rule: risk $250, skip when 1 MNQ is above $250 | 292 | $16,577 | -$4,017 | -$302 |

The cap skips only the 4 days with a stop above 200 points. For China, the $200 cap skips about 5% of trades.

### How to change the number of contracts
1. On the chart: Analysis >> Studies (or right click the chart >> Studies).
2. Select **Pre-Open Box Bot - New York** (or China) >> **Settings** >> Settings and Inputs tab.
3. For a fixed size: Sizing Mode = **Fixed Contracts**, then type the number in **Fixed Contracts**. For a bigger risk budget: change **Risk Per Trade $**, and maybe **Max Loss Per Trade $** too.
4. Click OK. The new size is used from the **next** trade. A trade that is already open keeps its size, stop and target.

Changing a setting makes Sierra recalculate the study. That is safe: the bot will not enter twice in the same session.
To change the size for just one day, change it before the breakout (for New York, before 09:35), then change it back after the trade.
Do not add or remove contracts by hand on an open trade: the stop and target orders keep their original size.

## Chart setup (important)

1. **Symbol: MNQ** (Micro Nasdaq, $2 per point). The median NY stop is about 70 points: $142 per MNQ, but $1,416 per NQ. With NQ almost every trade would be above the $400 max loss and be skipped.
2. **Bar period: 1 Min.** The bot does nothing on other periods and says so in the Message Log.
3. **Time zone: New York.** Global Settings >> General Settings >> Time Zone = New York, or set it in the chart settings. The bot logs the chart time zone and warns if it is not New York.
4. **Session times.** Either 24 hours on one chart (start 18:00:00, end 17:59:59), or one chart per study with only the hours it needs (Use Evening Session off):
   - **New York chart:** start 09:00:00, end 15:59:59 (box 09:00-09:30, signals until 15:00, flat 15:55).
   - **China chart:** start 20:00:00, end 02:59:59 (New York time). In winter the China box is 20:00-20:30 and the flat is 01:55; in summer the box is 21:00-21:30 and the flat is 02:55. Starting at 20:00 covers both, so you never need to change it.
   The chart must always include the 30-minute box. If the box is missing, the bot logs a warning at the open and does not trade.
   If Sierra resets your session times on a symbol change or a restart: Chart Settings >> Edit Global Symbol Settings, uncheck "Apply Intraday Session Times to Intraday Chart".
5. Days to load: 5 or more.
6. Trade account: `Sim1` for testing, your prop firm account later.
7. Turn on **Trade >> Auto Trading Enabled - Global** and **Trade >> Auto Trading Enabled - Chart**.

With a 24-hour chart you can put both studies on the same chart (their trading hours do not overlap). With limited session times, use one chart per study.

## Study settings

| Input | Default | Notes |
|---|---|---|
| Trading Enabled (send orders) | **No** | Safety. With No the bot draws the box, arrows and logs signals, but sends nothing. |
| Send Orders To Trade Service | **No** | No = Sierra simulation. Yes = real orders to the connected account (also turn Trade Simulation Mode off). |
| Sizing Mode | Risk Per Trade (min 1 contract) | Or Fixed Contracts. See "Position size". |
| Fixed Contracts | 1 | Used only in Fixed Contracts mode. |
| Risk Per Trade $ | 250 NY / 125 China | Used only in Risk Per Trade mode. China is at half risk, as in the money plan. |
| Max Loss Per Trade $ | 400 NY / 200 China | Hard cap, both modes. 0 = no cap. |
| Maximum Contracts | 10 | Used only in Risk Per Trade mode. Start small on a prop account. |
| Dollars Per Point | 0 | 0 = read from the symbol settings. Set 2 for MNQ or 20 for NQ if needed. |
| Candle Minutes | 5 NY / 2 China | Keep the backtested values. |
| Target (R multiple) | 3 NY / 5 China | Keep the backtested values. |
| Trade Side | Short Only NY / Both China | Keep the backtested values. |
| Minimum Bars In Box | 5 | Same data check as the backtest. |
| Max Delay After Candle Close | 2 min | If the data arrives late, the bot does not chase. |
| NYSE Holidays | 2026-11-26 to 2027-12-24 | **Update every January.** NY study only. |
| NYSE Early Close Days | 2026-11-27, 2026-12-24, 2027-11-26 | Update every January. |

## Test plan before real money

1. **Replay test (no risk, 1 hour).** Trade >> Trade Simulation Mode **On**. Trading Enabled = Yes, Send Orders = No.
   Chart >> Replay Chart, start at about 08:50 NY on one of the days in `tests/results/reference_signals_recent.csv` (for China, start at 20:50 NY the evening before).
   Check in Window >> Message Log and Trade >> Trade Orders:
   - "Box ready" at the open, with the same box as the table
   - the arrow and the "Breakout" message at the same time as the table
   - the order, then "Filled at ... Stop set to ... target set to ..."
   - the exit by stop, target, or "Flat time reached" at 15:55
   Prices can differ a little from the table if your chart uses another contract month or a back-adjusted continuous contract. Times and direction must match.
2. **Live simulation for 2 to 4 weeks.** Same settings, live data, Sim1 account. Compare each day with what you expect.
3. **Prop firm evaluation.** Chart trade account = your Tradeify (Rithmic) account, Send Orders To Trade Service = Yes, Trade Simulation Mode Off, small size.

## Messages in the Message Log

All messages start with `[PreOpenBox NY]` or `[PreOpenBox China]`:
- `Chart time zone: ... OK.` or a WARNING
- `Box ready: high ..., low ..., height ... points, N bars.` or a WARNING about session times
- `Breakout SHORT at ... Candle close ..., box ... - ....`
- `This side is not traded. No trade this session.` (NY first breakout up)
- `Trading Enabled = No. Signal only, no order.`
- `1 contract would lose $... at the stop (... points x $...), above the max loss of $.... Trade skipped.`
- `1 contract risks $..., more than the $... budget but under the max loss: taking the minimum of 1 contract.`
- `Fixed size is 3, reduced to 2 so the loss at the stop ($...) stays under the max loss of $....`
- `SHORT 1 contract(s) sent. Stop ... (loss at stop about $...), target 3.0R (set exactly after the fill).`
- `Filled at .... Stop set to ... (result 1), target set to ... (result 1).`
- `Flat time reached. Flatten request sent (result ...).`
- `Order refused: ...` (Sierra's own error text, for example Auto Trading disabled)

## How it was checked

- **58 unit tests** of the engine: dates, US summer/winter time switch days, China times on the New York clock, holidays, early closes, candle building, a candle whose last minute has no trade, first-breakout-only, both sizing modes and the max loss cap, target maths. Run: `g++ -O2 -std=c++17 tests/engine_replay.cpp -o tests/bin/engine_replay && tests/bin/engine_replay --selftest`
- **Same signals as the Python backtest.** The exact engine code of the bot was run on the 852,636 1-min bars (Jan 2024 to Oct 2026) and compared with the Python session engine on the same bars:

| Session | Breakout days | Identical (direction, candle time, box) | Trades the bot takes |
|---|---|---|---|
| New York, 5 min | 604 | 604 (100%) | 307 shorts, same as Python |
| China, 2 min | 613 | 613 (100%) | 613, same as Python |

  The only extra signal is 2026-10-30, the last day of the file, which Python drops because the data stops at 14:33.
- **Both DLLs** were built from the same source, with no compiler warnings. Each exports `scdll_DLLName`, `scdll_DLLVersion`, `scsf_PreOpenBoxBotNewYork` and `scsf_PreOpenBoxBotChina`, and only needs standard Windows system DLLs.

## Honest limits

- **The order part was not run inside Sierra Chart** (no Windows machine here). The engine is proven equal to the backtest, and the order code follows the ACSIL Trading documentation, but you must do the replay and sim tests above before any real account.
- The x64 DLL is built with MinGW GCC with the same flags as Sierra's Remote Build. The ARM64 DLL is built with clang for aarch64-windows (Sierra's Remote Build uses aarch64 MinGW g++). If the ARM64 DLL does not appear in Add Custom Study, use Option B.
- **The time exit flattens any position** on this chart's symbol and account during the flat window (15:55 to 16:55 NY, 01:55/02:55 + 1 hour for China). Do not trade this symbol by hand on the same account at those times.
- If Sierra Chart or the PC is off at the flat time, the position is not closed by the bot. Stop and target stay in place. A VPS avoids this.
- Early-close days: the bot stops signals at 13:00 and flattens at 13:10, because NQ stops at 13:15. The backtest simply used the last bar before 13:15.
- The backtest also required at least 10 bars in the first 30 minutes after the open. The bot cannot know the future, so it skips this check. With 1-min NQ bars it is always true.
- **Kill switches are not automated.** Follow them by hand from the trade log:
  - NY: stop if total is -6R or worse after 40 trades, below +1R after 100 trades, or drawdown reaches -25R.
  - China: stop if -7R after 40 trades, -5R after 100, -1R after 150, or drawdown reaches -20R.
- **Contract roll:** the bot trades the chart symbol. Change it to the next quarter (Mar, Jun, Sep, Dec) about a week before the 3rd Friday of the expiry month.
- Update the holiday and early-close inputs every year.
- If a future Sierra Chart update says the DLL must be recompiled, use Option B (Remote Build).

## Rebuild on Linux

```bash
sudo apt-get install g++-mingw-w64-x86-64-posix
pip install ziglang
SIERRA_HEADERS=/path/to/SierraChart/ACS_Source ./build/build_dlls.sh
python3 tests/compare_with_python.py
```
