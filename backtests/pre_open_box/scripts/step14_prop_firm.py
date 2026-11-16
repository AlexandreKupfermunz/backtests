"""
Step 14: Tradeify Select 50K with the real trades of the bot.
What is the chance to pass, and what is one account worth after all costs?

Rules used (Tradeify Help Center, checked 17 Nov 2026; CHECK AGAIN before buying):
  Select evaluation 50K
    profit target $3,000, max drawdown $2,000 end-of-day trailing, enforced in real time
    (touching the floor intraday fails the account), no daily loss limit,
    consistency 40% (best day <= 40% of total profit), min 3 trading days, max 40 micros.
    We do NOT lock the floor during the evaluation (the help page is not clear): conservative.
  Select Flex funded 50K (accounts bought after 1 Sep 2026)
    same $2,000 EOD trailing drawdown, locks at $50,100 when the EOD balance reaches $52,100
    or at the first payout request; no daily loss limit, no consistency rule;
    payout after every 5 winning days (day >= $150), up to 50% of (balance - 50,000),
    cap $2,500 per payout, minimum $250, after the 1st payout the cycle must be net positive;
    trader gets 90%. Size: 20 micros, 30 from +$1,500, 40 from +$2,000 (EOD).
  Prices: Select 50K $165, -30% with code NOV until 30 Nov 2026 = $115.50. Reset $109 (no promo).
  No activation fee.

Trades: the bot's final rules (New York shorts 5 min 3R, China both sides 2 min 5R), MNQ,
sized like the bot (Sizing Mode = Risk Per Trade, min 1 contract): floor(risk $ / loss of 1 MNQ),
at least 1, at most 10, and never more than the Max Loss Per Trade (1.6 x risk: $400 NY, $200 China),
else fewer contracts or the trade is skipped. Risk in points is measured from the fill (the bot uses the
signal candle close: almost the same).
The older rule (skip when 1 MNQ is above the risk budget) is kept as sizing="skip" for comparison.
commission $1.50 per contract round turn, 1 tick slippage per market order.
The intraday low of each trade (worst point before the exit) is used for the real-time drawdown check.
A trading day = CME day (18:00 to 17:00 New York): the China trade of the night comes first, then New York.

Method: block bootstrap of whole days (blocks of ~20 trading days keep good and bad streaks together),
10,000 paths of 12 months. Plus a check with the real order of the days (one start per day in history).
Scenarios: historical edge, half the edge, no edge (to see the pure cost).

Run:  python scripts/step14_prop_firm.py      Outputs: results/prop_firm/*.csv
"""
import os
import time

import numpy as np
import pandas as pd
from numba import njit

import _paths  # noqa: F401  (puts pre_open_box/ on sys.path)
import config
from pre_open.data.merge import load_combined_bars
from pre_open.data.candles import build_time_candles, add_atr
from pre_open.execution.managed_stops import StopRule, simulate
from step12_stops import SessionTrades, SETUPS

OUT = os.path.join(config.RESULTS_DIR, "prop_firm")
SEED = 14
N_PATHS = 10000
DAYS_PER_YEAR = 252
HORIZON_DAYS = 252
BLOCK_DAYS = 20
MNQ_POINT_VALUE = 2.0
COMMISSION_RT = 1.50

START = 50000.0
EVAL_TARGET = 3000.0
DRAWDOWN = 2000.0
CONSISTENCY = 0.40
EVAL_MIN_DAYS = 3
EVAL_MAX_MICROS = 40
LOCK_TRIGGER = 52100.0
LOCK_FLOOR = 50100.0
WIN_DAY = 150.0
PAYOUT_SHARE = 0.5
PAYOUT_CAP = 2500.0
PAYOUT_MIN = 250.0
SPLIT = 0.90
EVAL_PRICE = 115.50
RESET_PRICE = 109.0
MAX_ATTEMPTS = 5
BOT_MAX_CONTRACTS = 10          # bot input "Maximum Contracts" default
MAX_LOSS_FACTOR = 1.6           # bot defaults: max loss $400 for $250 risk (NY), $200 for $125 (China)


# ------------------------------------------------------------------------------------------- trades
def build_trade_table(bars_np, c5, slip):
    """One row per trade: session, CME day, per-contract P&L and intraday low, risk in points."""
    ts, o, h, l, c = bars_np
    rows = []
    for setup in SETUPS:
        st = SessionTrades(setup, bars_np, c5, slip)
        rule = StopRule("fixed", tp_r=setup["base_tp"])
        pts, exit_bar, reason, mfe = simulate(rule, (o, h, l, c, ts), {}, st.entry_bar, st.flat, st.last,
                                              st.direction, st.entry_fill, st.risk, st.atr, slip)
        for k in range(len(pts)):
            if np.isnan(pts[k]):
                continue
            a = int(st.entry_bar[k])
            b = int(exit_bar[k])
            if b > a:
                if st.direction[k] > 0:
                    worst = float(np.min(l[a:b]) - st.entry_fill[k])
                else:
                    worst = float(st.entry_fill[k] - np.max(h[a:b]))
            else:
                worst = 0.0
            worst = min(worst, float(pts[k]))
            rows.append({"session": setup["key"], "direction": int(st.direction[k]), "day": st.dates[k], "exit_ns": int(ts[b]),
                         "risk_pts": float(st.risk[k]), "pts": float(pts[k]), "worst_pts": worst,
                         "r": (float(pts[k]) - 4.5 / 20.0) / float(st.risk[k])})
    trades = pd.DataFrame(rows).sort_values("exit_ns").reset_index(drop=True)
    all_days = set()
    for setup in SETUPS:
        st = SessionTrades(setup, bars_np, c5, slip)
        all_days.update(pd.DatetimeIndex(st.all_dates).tolist())
    days = pd.DatetimeIndex(sorted(all_days))
    return trades, days


def contracts_for(risk_usd, risk_pts, sizing, max_loss_usd, max_contracts=BOT_MAX_CONTRACTS, point_value=MNQ_POINT_VALUE):
    """
    Whole contracts for one trade.
    sizing "bot"  : what the Sierra Chart bot does (Sizing Mode = Risk Per Trade, min 1 contract):
                    floor(risk $ / loss of 1 contract), at least 1, at most max_contracts,
                    then the hard cap: loss at the stop <= max_loss_usd, else fewer contracts (0 = skip).
    sizing "skip" : older rule: floor(risk $ / loss of 1 contract), 0 = skip.
    """
    loss_1 = risk_pts * point_value
    n = int(np.floor(risk_usd / loss_1 + 1e-9))
    if sizing == "bot":
        if n < 1:
            n = 1
        if n > max_contracts:
            n = max_contracts
        if max_loss_usd > 0:
            under_cap = int(np.floor(max_loss_usd / loss_1 + 1e-9))
            if n > under_cap:
                n = under_cap
    if n < 0:
        n = 0
    return n


def day_arrays(trades, days, risk_ny, risk_cn, haircut, china_side="both", sizing="bot"):
    """
    Per day, 2 slots (0 = China, earlier in the CME day; 1 = New York):
    contracts (before the account's cap), P&L per contract ($), intraday low per contract ($).
    haircut = share of the average R removed from every trade (0.5 = half the edge, 1.0 = no edge).
    china_side = "both", "long" or "short": which China trades are taken.
    sizing = "bot" (default, the Sierra bot rule, max loss = MAX_LOSS_FACTOR x risk) or "skip" (older rule).
    """
    if china_side == "long":
        trades = trades[(trades.session != "china") | (trades.direction > 0)]
    elif china_side == "short":
        trades = trades[(trades.session != "china") | (trades.direction < 0)]
    n = len(days)
    pos = {d: i for i, d in enumerate(days)}
    contracts = np.zeros((n, 2), dtype=np.int64)
    pnl_pc = np.zeros((n, 2))
    low_pc = np.zeros((n, 2))
    mean_r = trades.groupby("session")["r"].mean().to_dict()
    for row in trades.itertuples(index=False):
        if row.session == "china":
            slot = 0
            risk_usd = risk_cn
        else:
            slot = 1
            risk_usd = risk_ny
        if risk_usd <= 0:
            continue
        i = pos[row.day]
        n_c = contracts_for(risk_usd, row.risk_pts, sizing, MAX_LOSS_FACTOR * risk_usd)
        cut = haircut * mean_r[row.session] * row.risk_pts * MNQ_POINT_VALUE
        contracts[i, slot] = n_c
        pnl_pc[i, slot] = row.pts * MNQ_POINT_VALUE - COMMISSION_RT - cut
        low_pc[i, slot] = min(row.worst_pts * MNQ_POINT_VALUE - COMMISSION_RT, pnl_pc[i, slot])
    return contracts, pnl_pc, low_pc


def block_paths(n_days, n_paths, length, block, rng):
    """Stationary block bootstrap: random start, blocks of geometric length (mean `block`)."""
    paths = np.empty((n_paths, length), dtype=np.int64)
    p_new = 1.0 / block
    for p in range(n_paths):
        i = rng.integers(0, n_days)
        for t in range(length):
            paths[p, t] = i
            if rng.random() < p_new:
                i = rng.integers(0, n_days)
            else:
                i = (i + 1) % n_days
    return paths


# ------------------------------------------------------------------------------------------- account rules
@njit(cache=True)
def _day(contracts, pnl_pc, low_pc, d, cap):
    """P&L of one day and its intraday low (China first, then New York)."""
    pnl = 0.0
    low = 0.0
    traded = False
    for s in range(2):
        n = contracts[d, s]
        if n > cap:
            n = cap
        if n <= 0:
            continue
        traded = True
        if pnl + n * low_pc[d, s] < low:
            low = pnl + n * low_pc[d, s]
        pnl += n * pnl_pc[d, s]
    return pnl, low, traded


@njit(cache=True)
def run_evaluation(contracts, pnl_pc, low_pc, path, t0):
    """Returns (result, next day index). result: 1 pass, -1 fail, 0 not finished."""
    bal = START
    peak = START
    floor = START - DRAWDOWN
    days_traded = 0
    best_day = 0.0
    t = t0
    while t < path.shape[0]:
        pnl, low, traded = _day(contracts, pnl_pc, low_pc, path[t], EVAL_MAX_MICROS)
        t += 1
        if not traded:
            continue
        if bal + low <= floor:
            return -1, t
        bal += pnl
        days_traded += 1
        if pnl > best_day:
            best_day = pnl
        if bal > peak:
            peak = bal
        if peak - DRAWDOWN > floor:
            floor = peak - DRAWDOWN
        profit = bal - START
        if profit >= EVAL_TARGET and days_traded >= EVAL_MIN_DAYS and best_day <= CONSISTENCY * profit:
            return 1, t
    return 0, t


@njit(cache=True)
def run_funded(contracts, pnl_pc, low_pc, path, t0, keep_cushion):
    """
    Select Flex. keep_cushion = profit to keep above the $50,100 lock after a payout
    (0 = take the maximum the rules allow).
    Returns (gross payouts requested, number of payouts, breached 0/1, days funded, day of first payout).
    """
    bal = START
    peak = START
    floor = START - DRAWDOWN
    locked = False
    win_days = 0
    cycle = 0.0
    paid = 0.0
    n_pay = 0
    first_pay = -1
    t = t0
    while t < path.shape[0]:
        profit_eod = bal - START
        if profit_eod >= 2000.0:
            cap = 40
        elif profit_eod >= 1500.0:
            cap = 30
        else:
            cap = 20
        pnl, low, traded = _day(contracts, pnl_pc, low_pc, path[t], cap)
        t += 1
        if not traded:
            continue
        if bal + low <= floor:
            return paid, n_pay, 1, t - t0, first_pay
        bal += pnl
        cycle += pnl
        if pnl >= WIN_DAY:
            win_days += 1
        if not locked:
            if bal > peak:
                peak = bal
            if peak - DRAWDOWN > floor:
                floor = peak - DRAWDOWN
            if bal >= LOCK_TRIGGER:
                floor = LOCK_FLOOR
                locked = True
        if win_days >= 5 and (n_pay == 0 or cycle > 0.0):
            amount = PAYOUT_SHARE * (bal - START)
            if amount > PAYOUT_CAP:
                amount = PAYOUT_CAP
            room = bal - (LOCK_FLOOR + keep_cushion)
            if amount > room:
                amount = room
            if amount >= PAYOUT_MIN:
                if not locked:
                    floor = LOCK_FLOOR
                    locked = True
                bal -= amount
                paid += amount
                n_pay += 1
                if first_pay < 0:
                    first_pay = t - t0
                win_days = 0
                cycle = 0.0
    return paid, n_pay, 0, t - t0, first_pay


@njit(cache=True)
def run_program(contracts, pnl_pc, low_pc, paths, keep_cushion, max_attempts):
    """
    12 months per path: buy the evaluation, reset after each fail (up to max_attempts),
    then trade the funded account until it breaches or the 12 months end.
    """
    n = paths.shape[0]
    fees = np.zeros(n)
    attempts = np.zeros(n, dtype=np.int64)
    passed = np.zeros(n, dtype=np.int64)
    first_try = np.zeros(n, dtype=np.int64)
    pass_day = np.full(n, -1, dtype=np.int64)
    paid = np.zeros(n)
    n_pay = np.zeros(n, dtype=np.int64)
    breached = np.zeros(n, dtype=np.int64)
    for p in range(n):
        t = 0
        k = 0
        while k < max_attempts and t < paths.shape[1]:
            if k == 0:
                fees[p] += EVAL_PRICE
            else:
                fees[p] += RESET_PRICE
            k += 1
            res, t = run_evaluation(contracts, pnl_pc, low_pc, paths[p], t)
            if res == 1:
                passed[p] = 1
                pass_day[p] = t
                if k == 1:
                    first_try[p] = 1
                break
            if res == 0:
                break
        attempts[p] = k
        if passed[p] == 1:
            g, m, b, _, _ = run_funded(contracts, pnl_pc, low_pc, paths[p], t, keep_cushion)
            paid[p] = g
            n_pay[p] = m
            breached[p] = b
    return fees, attempts, passed, first_try, pass_day, paid, n_pay, breached


@njit(cache=True)
def first_attempt_stats(contracts, pnl_pc, low_pc, paths):
    n = paths.shape[0]
    res = np.zeros(n, dtype=np.int64)
    days = np.zeros(n, dtype=np.int64)
    for p in range(n):
        r, t = run_evaluation(contracts, pnl_pc, low_pc, paths[p], 0)
        res[p] = r
        days[p] = t
    return res, days


# ------------------------------------------------------------------------------------------- main
def summarise(label, risk_ny, risk_cn, edge, cushion, out):
    fees, attempts, passed, first_try, pass_day, paid, n_pay, breached = out
    net = SPLIT * paid - fees
    funded = passed == 1
    return {"setting": label, "NY risk $": risk_ny, "China risk $": risk_cn, "edge": edge, "keep after payout $": cushion,
            "pass 1st try": first_try.mean(), "funded within 5 tries": funded.mean(),
            "avg fees $": fees.mean(), "avg tries": attempts.mean(),
            "median days to pass": float(np.median(pass_day[funded])) if funded.any() else np.nan,
            "funded: breached in 12 mo": breached[funded].mean() if funded.any() else np.nan,
            "funded: avg payouts": n_pay[funded].mean() if funded.any() else np.nan,
            "avg money received $": (SPLIT * paid).mean(), "EV per account $": net.mean(),
            "median $": float(np.median(net)), "chance to lose money": float(np.mean(net < 0)),
            "5% worst $": float(np.percentile(net, 5)), "95% best $": float(np.percentile(net, 95))}


def main():
    clock = time.time()
    os.makedirs(OUT, exist_ok=True)
    rng = np.random.default_rng(SEED)
    bars = load_combined_bars()
    ts = bars["ts_ny"].values.astype("datetime64[ns]").astype(np.int64)
    bars_np = (ts, bars["open"].values.astype(np.float64), bars["high"].values.astype(np.float64),
               bars["low"].values.astype(np.float64), bars["close"].values.astype(np.float64))
    c5 = build_time_candles(bars, 5)
    add_atr(c5, 14, "atr14")
    c5 = c5[["end", "atr14"]]
    del bars
    slip = config.SLIPPAGE_TICKS * config.TICK_SIZE
    trades, days = build_trade_table(bars_np, c5, slip)
    trades.to_csv(os.path.join(OUT, "trades_used.csv"), index=False, float_format="%.4f")
    print(str(len(trades)) + " trades on " + str(len(days)) + " CME days")

    paths = block_paths(len(days), N_PATHS, HORIZON_DAYS, BLOCK_DAYS, rng)

    rows = []
    settings = [("NY $250 + China $125 (bot default)", 250.0, 125.0),
                ("NY $200 + China $100", 200.0, 100.0),
                ("NY $150 + China $75", 150.0, 75.0),
                ("NY $300 + China $150", 300.0, 150.0),
                ("NY $250 only", 250.0, 0.0),
                ("NY $250 + China $250", 250.0, 250.0)]
    for label, rny, rcn in settings:
        for edge, cut in [("historical", 0.0), ("half", 0.5), ("none", 1.0)]:
            arrs = day_arrays(trades, days, rny, rcn, cut)
            for cushion in [0.0, 1000.0, 2000.0, 3000.0, 4000.0]:
                out = run_program(arrs[0], arrs[1], arrs[2], paths, cushion, MAX_ATTEMPTS)
                rows.append(summarise(label, rny, rcn, edge, cushion, out))
    table = pd.DataFrame(rows)
    table.to_csv(os.path.join(OUT, "tradeify_select_flex.csv"), index=False, float_format="%.4f")

    # reality check: first evaluation started on each real day, real order of the days (no resampling)
    real_rows = []
    order = np.arange(len(days), dtype=np.int64)
    for label, rny, rcn in settings[:3]:
        arrs = day_arrays(trades, days, rny, rcn, 0.0)
        starts = np.arange(0, len(days) - 60)
        res = []
        dur = []
        for s in starts:
            r, t = run_evaluation(arrs[0], arrs[1], arrs[2], order[s:], 0)
            res.append(r)
            dur.append(t)
        res = np.array(res)
        done = res != 0
        real_rows.append({"setting": label, "start days": int(len(res)), "finished": int(done.sum()),
                          "pass": float(np.mean(res[done] == 1)), "fail": float(np.mean(res[done] == -1)),
                          "median days": float(np.median(np.array(dur)[done]))})
    real = pd.DataFrame(real_rows)
    real.to_csv(os.path.join(OUT, "evaluation_real_order.csv"), index=False, float_format="%.4f")

    # how long until the first payout, default setting
    arrs = day_arrays(trades, days, 250.0, 125.0, 0.0)
    res, d_eval = first_attempt_stats(arrs[0], arrs[1], arrs[2], paths)
    timing = {"eval pass 1st try": float(np.mean(res == 1)), "eval fail 1st try": float(np.mean(res == -1)),
              "eval median trading days when passed": float(np.median(d_eval[res == 1])),
              "eval median trading days when failed": float(np.median(d_eval[res == -1]))}
    first_pays = []
    for p in range(2000):
        r, t = run_evaluation(arrs[0], arrs[1], arrs[2], paths[p], 0)
        if r == 1:
            g, m, b, dd, fp = run_funded(arrs[0], arrs[1], arrs[2], paths[p], t, 1000.0)
            if fp >= 0:
                first_pays.append(fp)
    timing["funded median days to first payout"] = float(np.median(first_pays)) if first_pays else np.nan
    pd.Series(timing).to_csv(os.path.join(OUT, "timing.csv"), header=["value"], float_format="%.4f")

    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 30)
    print(table.round(3).to_string(index=False))
    print(real.round(3).to_string(index=False))
    print(pd.Series(timing).round(3).to_string())
    print("done in " + str(int(time.time() - clock)) + " s")


if __name__ == "__main__":
    main()
