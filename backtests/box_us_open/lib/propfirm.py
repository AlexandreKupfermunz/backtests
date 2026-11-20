"""
Monte Carlo of prop firm accounts (rules read on the websites on 20-21/11/2026, see the report).

Input per day (one trade per day at most, the two frozen configs have 1 trade):
    pnl1[d]  : $ for 1 contract, net of slippage and commission (0 if no trade)
    mae1[d]  : worst open loss of the day for 1 contract, $ (<= 0), commission included
    want[d]  : contracts wanted by the sizing = floor(risk $ / (stop ticks x tick value)) (0 = no trade)
A path = block bootstrap of days (blocks of 5 days). One account = one path.
Breach : balance + contracts x mae1 <= floor (open loss included).
Target : checked on the balance at the end of the day (prudent).
Soft daily loss limit (DLL) : if contracts x mae1 <= -DLL, the day ends at -DLL (positions flattened).
"""
import numpy as np
from numba import njit

BLOCK = 5


@njit(cache=True)
def next_day(pos, k, n):
    """Block bootstrap: returns (new pos, new k). k counts days in the current block."""
    if k >= BLOCK or pos + 1 >= n:
        return np.random.randint(0, n), 1
    return pos + 1, k + 1


@njit(cache=True)
def day_result(pnl1, mae1, cts, dll):
    p = cts * pnl1
    m = cts * mae1
    if dll > 0 and m <= -dll:
        return -dll, -dll
    if m > 0:
        m = 0.0
    return p, m


@njit(cache=True)
def static_stage(pnl1, mae1, want, pos, k, dd, target, cap, dll, horizon):
    """Static drawdown, target on the end-of-day balance. Returns (result 1 pass / 0 breach / -1 time out,
    days used, pos, k)."""
    n = pnl1.shape[0]
    bal = 0.0
    for day in range(horizon):
        pos, k = next_day(pos, k, n)
        cts = want[pos]
        if cts > cap:
            cts = cap
        p, m = day_result(pnl1[pos], mae1[pos], cts, dll)
        if bal + m <= -dd:
            return 0, day + 1, pos, k
        bal += p
        if bal <= -dd:
            return 0, day + 1, pos, k
        if bal >= target:
            return 1, day + 1, pos, k
    return -1, horizon, pos, k


@njit(cache=True)
def phidias_e2l(pnl1, mae1, want_eval, want_live, dd, target, cap, live_credit, live_cap, n_acc, horizon, seed):
    """Express to Live: evaluation, then CASH (same rules), then 'Switch to Live' (fixed bonus paid outside),
    then a LIVE account whose loss limit is the credit ; all profit above the credit is withdrawn daily
    (min 500 $). Returns per account: [eval passed, cash passed, live gross withdrawn $, days]."""
    np.random.seed(seed)
    n = pnl1.shape[0]
    out = np.zeros((n_acc, 4))
    for a in range(n_acc):
        pos = np.random.randint(0, n)
        k = 0
        r1, d1, pos, k = static_stage(pnl1, mae1, want_eval, pos, k, dd, target, cap, 0.0, horizon)
        days = d1
        if r1 == 1:
            out[a, 0] = 1
            r2, d2, pos, k = static_stage(pnl1, mae1, want_eval, pos, k, dd, target, cap, 0.0, horizon)
            days += d2
            if r2 == 1:
                out[a, 1] = 1
                bal = live_credit
                got = 0.0
                for day in range(horizon):
                    pos, k = next_day(pos, k, n)
                    cts = want_live[pos]
                    if cts > live_cap:
                        cts = live_cap
                    p, m = day_result(pnl1[pos], mae1[pos], cts, 0.0)
                    if bal + m <= 0:
                        break
                    bal += p
                    if bal <= 0:
                        break
                    if bal - live_credit >= 500.0:
                        got += bal - live_credit
                        bal = live_credit
                out[a, 2] = got
        out[a, 3] = days
    return out


@njit(cache=True)
def tradeify_miami(pnl1, mae1, want, dd, target, cap, dll, min_payout, total_cap, n_acc, horizon, seed):
    """Miami V2: evaluation (static DD, target once, soft DLL), then a NEW funded account with a static floor
    that never moves ; when profit above the start >= the minimum payout, everything above the start is
    requested. Stops at breach, at the 12 000 $ cap, or at the horizon.
    Returns per account: [eval passed, gross requested $, days]."""
    np.random.seed(seed)
    n = pnl1.shape[0]
    out = np.zeros((n_acc, 3))
    for a in range(n_acc):
        pos = np.random.randint(0, n)
        k = 0
        r1, d1, pos, k = static_stage(pnl1, mae1, want, pos, k, dd, target, cap, dll, horizon)
        days = d1
        if r1 == 1:
            out[a, 0] = 1
            bal = 0.0
            got = 0.0
            for day in range(horizon):
                pos, k = next_day(pos, k, n)
                cts = want[pos]
                if cts > cap:
                    cts = cap
                p, m = day_result(pnl1[pos], mae1[pos], cts, dll)
                days += 1
                if bal + m <= -dd:
                    break
                bal += p
                if bal <= -dd:
                    break
                if bal >= min_payout:
                    amount = bal
                    if got + amount > total_cap:
                        amount = total_cap - got
                    got += amount
                    bal -= amount
                    if got >= total_cap:
                        break
            out[a, 1] = got
        out[a, 2] = days
    return out


@njit(cache=True)
def bulenox_cap(size_k, profit):
    """Option 2 scaling plan, in micros (1 mini = 10 micros)."""
    if size_k == 25:
        if profit <= 1500:
            return 20
        return 30
    if profit <= 1500:
        return 20
    if profit <= 4000:
        return 40
    return 70


@njit(cache=True)
def bulenox_opt2(pnl1, mae1, want, size_k, dd, target, dll, reserve, max_pay, access_days, n_acc, horizon, seed):
    """Option 2 (EOD). Qualification: EOD trailing drawdown, soft DLL, scaling, must pass within the 30-day
    access (access_days trading days). Master: EOD trailing until the floor reaches start + 100 (then fixed,
    and the DLL is removed) ; payout when >= 10 trading days in the cycle, best day <= 40 % of the cycle
    P&L (first payout: P&L since the start, reserve included), balance >= start + reserve + 1000 ;
    amount = min(max payout, balance - start - reserve) ; up to 3 payouts.
    Returns per account: [qualification passed, gross paid $, payouts, days]."""
    np.random.seed(seed)
    n = pnl1.shape[0]
    out = np.zeros((n_acc, 4))
    for a in range(n_acc):
        pos = np.random.randint(0, n)
        k = 0
        bal = 0.0
        peak = 0.0
        passed = False
        days = 0
        for day in range(access_days):
            pos, k = next_day(pos, k, n)
            days += 1
            cts = want[pos]
            cap = bulenox_cap(size_k, bal)
            if cts > cap:
                cts = cap
            p, m = day_result(pnl1[pos], mae1[pos], cts, dll)
            floor = peak - dd
            if bal + m <= floor:
                break
            bal += p
            if bal <= floor:
                break
            if bal > peak:
                peak = bal
            if bal >= target:
                passed = True
                break
        if not passed:
            out[a, 3] = days
            continue
        out[a, 0] = 1
        bal = 0.0
        peak = 0.0
        locked = False
        got = 0.0
        n_pay = 0
        cyc_days = 0
        cyc_pnl = 0.0
        cyc_best = 0.0
        first = True
        for day in range(horizon):
            pos, k = next_day(pos, k, n)
            days += 1
            cts = want[pos]
            cap = bulenox_cap(size_k, bal)
            if cts > cap:
                cts = cap
            use_dll = dll
            if locked:
                use_dll = 0.0
            p, m = day_result(pnl1[pos], mae1[pos], cts, use_dll)
            floor = 100.0
            if not locked:
                floor = peak - dd
            if bal + m <= floor:
                break
            bal += p
            if bal <= floor:
                break
            if bal > peak:
                peak = bal
            if (not locked) and peak - dd >= 100.0:
                locked = True
            if cts > 0:
                cyc_days += 1
                cyc_pnl += p
                if p > cyc_best:
                    cyc_best = p
            total = cyc_pnl
            if first:
                total = bal
            if cyc_days >= 10 and total > 0 and cyc_best <= 0.4 * total and bal >= reserve + 1000.0:
                amount = bal - reserve
                if amount > max_pay:
                    amount = max_pay
                got += amount
                bal -= amount
                n_pay += 1
                first = False
                cyc_days = 0
                cyc_pnl = 0.0
                cyc_best = 0.0
                if n_pay >= 3:
                    break
        out[a, 1] = got
        out[a, 2] = n_pay
        out[a, 3] = days
    return out
