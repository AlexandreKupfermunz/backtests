"""
Prop firm account rules for the bot's trades (numba), used by step 22.

Day layout (same as step 14): for each trading day, 2 slots (0 = China, earlier in the CME day; 1 = New York).
  contracts[d, s]  whole MNQ contracts the bot takes (0 = no trade)
  pnl[d, s]        final P&L per contract in $ (commission and any haircut included)
  low[d, s]        worst point per contract in $ before the exit (for end-of-day accounts)
  poff[d, s], plen[d, s], path[]   the trade's intraday path per contract in POINTS (zigzag, last point = exit),
                                   for real-time trailing drawdowns (Bulenox Option 1)

Bulenox 50K (checked 17 Nov 2026 on review sites; CHECK AT CHECKOUT):
  Qualification: target $3,000, drawdown $2,500, no minimum days, no consistency rule.
    Option 1: trailing drawdown in real time on the highest equity INCLUDING open profit, no daily loss limit.
    Option 2: end-of-day trailing drawdown (enforced intraday), daily loss limit $1,100 (the day stops, the account lives).
  Master: same drawdown type; it stops trailing at $50,100 (start + $100).
    Payout: at least 10 trading days in the period, best day <= 40% of the period's P&L,
    $2,600 must stay in the account (so you withdraw only above $52,600), min $1,000, first 3 payouts max $1,500,
    you keep 100% of the first $10,000 then 90%.
  Conservative choices: the drawdown keeps trailing during the Qualification (no lock); one payout check per day.
"""
import numpy as np
from numba import njit

START = 50000.0
B_DD = 2500.0
B_TARGET = 3000.0
B_DLL = 1100.0
B_LOCK = 50100.0
B_RESERVE = 52600.0
B_MIN_DAYS = 10
B_CONSISTENCY = 0.40
B_MIN_PAY = 1000.0
B_FIRST_CAP = 1500.0
B_MAX_MICROS_OPT1 = 70
B_MAX_MICROS_OPT2 = 20       # scaling plan starts at 2 minis = 20 micros (the bot never needs more than 10)
POINT_VALUE = 2.0


@njit(cache=True)
def _day_eod(contracts, pnl, low, d, cap, dll):
    """End-of-day account: P&L of the day and its intraday low; the daily loss limit stops the day."""
    day = 0.0
    lo = 0.0
    traded = False
    for s in range(2):
        n = contracts[d, s]
        if n > cap:
            n = cap
        if n <= 0:
            continue
        traded = True
        if day + n * low[d, s] < lo:
            lo = day + n * low[d, s]
        day += n * pnl[d, s]
        if dll > 0.0 and lo <= -dll:
            # the daily loss limit flattens at -dll; nothing else that day
            return -dll, -dll, traded
    return day, lo, traded


@njit(cache=True)
def _day_realtime(contracts, pnl, poff, plen, path, d, cap, bal, peak, floor, locked, dd, lock_level):
    """
    Real-time trailing account. Walks each trade's path; the peak includes open profit.
    Returns (new balance, peak, floor, locked, breached, traded).
    """
    traded = False
    for s in range(2):
        n = contracts[d, s]
        if n > cap:
            n = cap
        if n <= 0:
            continue
        traded = True
        o = poff[d, s]
        m = plen[d, s]
        for k in range(m - 1):
            eq = bal + n * path[o + k] * POINT_VALUE
            if eq <= floor:
                return bal, peak, floor, locked, True, traded
            if eq > peak:
                peak = eq
                if not locked:
                    f = peak - dd
                    if f >= lock_level:
                        f = lock_level
                        locked = True
                    if f > floor:
                        floor = f
        bal = bal + n * pnl[d, s]
        if bal <= floor:
            return bal, peak, floor, locked, True, traded
        if bal > peak:
            peak = bal
            if not locked:
                f = peak - dd
                if f >= lock_level:
                    f = lock_level
                    locked = True
                if f > floor:
                    floor = f
    return bal, peak, floor, locked, False, traded


@njit(cache=True)
def bulenox_eval(mode, contracts, pnl, low, poff, plen, path, days, t0):
    """mode 1 = Option 1 (real-time trailing), 2 = Option 2 (EOD + daily loss limit).
    Returns (1 pass / -1 fail / 0 not finished, next day index, trading days used)."""
    bal = START
    peak = START
    floor = START - B_DD
    locked = False
    t = t0
    while t < days.shape[0]:
        d = days[t]
        t += 1
        if mode == 1:
            bal, peak, floor, locked, breached, traded = _day_realtime(contracts, pnl, poff, plen, path, d,
                                                                       B_MAX_MICROS_OPT1, bal, peak, floor, False,
                                                                       B_DD, 1e18)
            if breached:
                return -1, t, t - t0
        else:
            day, lo, traded = _day_eod(contracts, pnl, low, d, B_MAX_MICROS_OPT2, B_DLL)
            if not traded:
                continue
            if bal + lo <= floor:
                return -1, t, t - t0
            bal += day
            if bal > peak:
                peak = bal
            if peak - B_DD > floor:
                floor = peak - B_DD
        if bal >= START + B_TARGET:
            return 1, t, t - t0
    return 0, t, t - t0


@njit(cache=True)
def bulenox_master(mode, contracts, pnl, low, poff, plen, path, days, t0, keep_extra):
    """Returns (gross payouts, number of payouts, breached 0/1, day index of the first payout or -1)."""
    bal = START
    peak = START
    floor = START - B_DD
    locked = False
    period_days = 0
    period_pnl = 0.0
    best_day = 0.0
    paid = 0.0
    n_pay = 0
    first = -1
    t = t0
    while t < days.shape[0]:
        d = days[t]
        t += 1
        before = bal
        if mode == 1:
            bal, peak, floor, locked, breached, traded = _day_realtime(contracts, pnl, poff, plen, path, d,
                                                                       B_MAX_MICROS_OPT1, bal, peak, floor, locked,
                                                                       B_DD, B_LOCK)
            if breached:
                return paid, n_pay, 1, first
            day = bal - before
        else:
            day, lo, traded = _day_eod(contracts, pnl, low, d, B_MAX_MICROS_OPT2, B_DLL)
            if not traded:
                continue
            if bal + lo <= floor:
                return paid, n_pay, 1, first
            bal += day
            if not locked:
                if bal > peak:
                    peak = bal
                f = peak - B_DD
                if f >= B_LOCK:
                    f = B_LOCK
                    locked = True
                if f > floor:
                    floor = f
        if not traded:
            continue
        period_days += 1
        period_pnl += day
        if day > best_day:
            best_day = day
        if period_days >= B_MIN_DAYS and period_pnl > 0.0 and best_day <= B_CONSISTENCY * period_pnl:
            cap = 1e18
            if n_pay < 3:
                cap = B_FIRST_CAP
            amount = bal - (B_RESERVE + keep_extra)
            if amount > cap:
                amount = cap
            if amount >= B_MIN_PAY:
                bal -= amount
                paid += amount
                n_pay += 1
                if first < 0:
                    first = t
                period_days = 0
                period_pnl = 0.0
                best_day = 0.0
    return paid, n_pay, 0, first


@njit(cache=True)
def bulenox_program(mode, contracts, pnl, low, poff, plen, path, paths, keep_extra, monthly_fee, activation,
                    max_attempts):
    """12 months per path: qualification (monthly fee per started 21 trading days, new purchase after a fail,
    up to max_attempts), then the Master account until it breaches or the 12 months end."""
    n = paths.shape[0]
    fees = np.zeros(n)
    passed = np.zeros(n, dtype=np.int64)
    first_try = np.zeros(n, dtype=np.int64)
    pass_day = np.full(n, -1, dtype=np.int64)
    first_pay = np.full(n, -1, dtype=np.int64)
    paid = np.zeros(n)
    received = np.zeros(n)
    n_pay = np.zeros(n, dtype=np.int64)
    breached = np.zeros(n, dtype=np.int64)
    for p in range(n):
        t = 0
        k = 0
        while k < max_attempts and t < paths.shape[1]:
            k += 1
            res, t2, used = bulenox_eval(mode, contracts, pnl, low, poff, plen, path, paths[p], t)
            months = (used + 20) // 21
            if months < 1:
                months = 1
            fees[p] += months * monthly_fee
            t = t2
            if res == 1:
                passed[p] = 1
                pass_day[p] = t
                if k == 1:
                    first_try[p] = 1
                break
            if res == 0:
                break
        if passed[p] == 1:
            fees[p] += activation
            g, m, b, fp = bulenox_master(mode, contracts, pnl, low, poff, plen, path, paths[p], t, keep_extra)
            paid[p] = g
            n_pay[p] = m
            breached[p] = b
            first_pay[p] = fp
            if g <= 10000.0:
                received[p] = g
            else:
                received[p] = 10000.0 + 0.9 * (g - 10000.0)
    return fees, passed, first_try, pass_day, paid, received, n_pay, breached, first_pay


@njit(cache=True)
def zigzag(high, low, entry_bar, exit_bar, direction, entry, final_pts, thr, out_off, out_len, buf):
    """Compress each trade's bar path (points, direction-adjusted) into turning points >= thr apart.
    Within a bar the favourable extreme is taken first (harsher for a trailing drawdown). Last point = exit."""
    pos = 0
    for k in range(entry_bar.shape[0]):
        out_off[k] = pos
        a = entry_bar[k]
        b = exit_bar[k]
        if a < 0 or b < a:
            out_len[k] = 0
            continue
        start = pos
        buf[pos] = 0.0
        pos += 1
        cur = 0.0
        dirn = 0
        for i in range(a, b):
            if direction[k] > 0:
                fav = high[i] - entry[k]
                adv = low[i] - entry[k]
            else:
                fav = entry[k] - low[i]
                adv = entry[k] - high[i]
            for x in (fav, adv):
                if dirn >= 0:
                    if x > cur:
                        cur = x
                        if dirn == 0 and cur >= thr:
                            dirn = 1
                    elif cur - x >= thr:
                        buf[pos] = cur
                        pos += 1
                        cur = x
                        dirn = -1
                else:
                    if x < cur:
                        cur = x
                    elif x - cur >= thr:
                        buf[pos] = cur
                        pos += 1
                        cur = x
                        dirn = 1
        buf[pos] = cur
        pos += 1
        buf[pos] = final_pts[k]
        pos += 1
        out_len[k] = pos - start
    return pos
