"""
Trade engine of the box_us_open study. All prices in ticks. Works day by day on the bars of the day
window (bars starting in [09:30, 16:00) New York).

ENTRY (first trade of the day, between 09:30 and the end of the entry window W):
    0 stop    : first bar whose high reaches box_hi + 1 (long) or low reaches box_lo - 1 (short).
                Fill = max(box_hi + 1, bar open) + slip (long). Both sides in the same bar -> no trade.
    1 close5  : first 5-minute candle (from 09:30) that CLOSES above box_hi (long) or below box_lo (short),
                the candle must end at or before W. Fill = open of the first bar after the candle + slip.
    2 retest  : after a break (as in 'stop'), a limit order at the box edge (box_hi for a long).
                Filled when a later bar (before W) trades 1 tick through it (low <= box_hi - 1). Fill = box_hi, no slip.
SECOND TRADE (n_trades = 2, 'reversal'): only if trade 1 was STOPPED and exits before W. Same entry rule,
    opposite side, searched from the bar after the stop.

STOP (distance d_sl from the fill E):
    0 fixed ticks ; 1 ATR (n = 5 or 20) x m ; 2 box other side (box_lo - 1 for a long) ;
    3 box middle ; 4 back in the box: box_hi - max(2, 0.1 x box) for a long. Minimum 2 ticks.
TARGET (distance d_tp):
    0 fixed ticks ; 1 ATR20 x m ; 2 k x box height ; 3 none (time exit only). Minimum 1 tick.
EXIT (worst case when the order inside a bar is unknown):
    stop   : entry bar included (its low may come after the fill: we assume the worst) ; fill = min(stop, open) - slip
    target : from the bar AFTER the entry bar, when the high passes the target by 1 tick ; fill = target
    stop and target in the same bar -> stop
    time   : open of the first bar starting at or after the exit time - slip (or last close of the day)
MIRROR (null test): same entry bar and raw price, opposite side, same d_sl and d_tp, same exit time.
Output: pnl in ticks net of slippage, GROSS of commission (commission is added per contract later).
"""
import numpy as np
from numba import njit, prange

NONE = 1 << 30
MIN_NS = 60 * 1_000_000_000

# ---------------------------------------------------------------- range queries (sparse tables)


@njit(cache=True)
def build_sparse(x, is_min):
    n = x.shape[0]
    K = 1
    while (1 << K) <= n:
        K += 1
    tab = np.empty((K, n), dtype=np.int64)
    for i in range(n):
        tab[0, i] = x[i]
    for k in range(1, K):
        half = 1 << (k - 1)
        for i in range(n):
            j = i + half
            if j < n:
                a = tab[k - 1, i]
                b = tab[k - 1, j]
                if is_min:
                    if b < a:
                        a = b
                else:
                    if b > a:
                        a = b
                tab[k, i] = a
            else:
                tab[k, i] = tab[k - 1, i]
    return tab


@njit(cache=True)
def first_le(tab, start, end, v):
    """First index i in [start, end) with x[i] <= v, or NONE."""
    if start >= end:
        return NONE
    i = start
    K = tab.shape[0]
    for k in range(K - 1, -1, -1):
        step = 1 << k
        if i + step <= end and tab[k, i] > v:
            i += step
    if i < end and tab[0, i] <= v:
        return i
    return NONE


@njit(cache=True)
def first_ge(tab, start, end, v):
    """First index i in [start, end) with x[i] >= v, or NONE."""
    if start >= end:
        return NONE
    i = start
    K = tab.shape[0]
    for k in range(K - 1, -1, -1):
        step = 1 << k
        if i + step <= end and tab[k, i] < v:
            i += step
    if i < end and tab[0, i] >= v:
        return i
    return NONE


@njit(cache=True)
def range_min(tab, a, b):
    """min of x[a..b] inclusive (a <= b)."""
    n = b - a + 1
    k = 0
    while (1 << (k + 1)) <= n:
        k += 1
    x = tab[k, a]
    y = tab[k, b - (1 << k) + 1]
    if y < x:
        return y
    return x


@njit(cache=True)
def range_max(tab, a, b):
    n = b - a + 1
    k = 0
    while (1 << (k + 1)) <= n:
        k += 1
    x = tab[k, a]
    y = tab[k, b - (1 << k) + 1]
    if y > x:
        return y
    return x


# ---------------------------------------------------------------- entries


@njit(cache=True)
def find_entry(etype, side_req, start, wend, t, o, h, l, c, hi, lo, w_ns):
    """Returns (entry bar, raw price, side) or (NONE, 0, 0). Bars [start, wend) are allowed for the
    signal. side_req = 0: any side ; +1 / -1: only that side."""
    n = t.shape[0]
    if etype == 0 or etype == 2:
        b = NONE
        side = 0
        raw = 0
        for i in range(start, wend):
            up = h[i] >= hi + 1
            dn = l[i] <= lo - 1
            if side_req == 1:
                dn = False
            elif side_req == -1:
                up = False
            if up and dn:
                return NONE, 0, 0
            if up:
                b = i
                side = 1
                if o[i] > hi + 1:
                    raw = o[i]
                else:
                    raw = hi + 1
                break
            if dn:
                b = i
                side = -1
                if o[i] < lo - 1:
                    raw = o[i]
                else:
                    raw = lo - 1
                break
        if b == NONE:
            return NONE, 0, 0
        if etype == 0:
            return b, raw, side
        # retest: limit at the edge, filled when a later bar trades 1 tick through it
        for j in range(b + 1, wend):
            if side == 1:
                if l[j] <= hi - 1:
                    return j, hi, 1
            else:
                if h[j] >= lo + 1:
                    return j, lo, -1
        return NONE, 0, 0
    # etype == 1 : close of a 5-minute candle beyond the box
    five = 5 * MIN_NS
    first = start
    if first < 1:
        first = 1
    for i in range(first, n):
        cid_prev = t[i - 1] // five
        cid = t[i] // five
        if cid != cid_prev:
            candle_end = (cid_prev + 1) * five
            if candle_end > w_ns:
                return NONE, 0, 0
            last_close = c[i - 1]
            go_up = last_close > hi
            go_dn = last_close < lo
            if side_req == 1:
                go_dn = False
            elif side_req == -1:
                go_up = False
            if go_up:
                return i, o[i], 1
            if go_dn:
                return i, o[i], -1
    return NONE, 0, 0


# ---------------------------------------------------------------- distances


@njit(cache=True)
def stop_distance(kind, a, b, side, E, hi, lo, atr5, atr20):
    d = 0
    if kind == 0:
        d = a
    elif kind == 1:
        atr = atr20
        if a == 0:
            atr = atr5
        d = int(round(b / 100.0 * atr))
    elif kind == 2:
        if side == 1:
            d = E - (lo - 1)
        else:
            d = (hi + 1) - E
    elif kind == 3:
        mid = (hi + lo) // 2
        if side == 1:
            d = E - mid
        else:
            d = mid - E
    else:
        back = int(round(0.1 * (hi - lo)))
        if back < 2:
            back = 2
        if side == 1:
            d = E - (hi - back)
        else:
            d = (lo + back) - E
    if d < 2:
        d = 2
    return d


@njit(cache=True)
def target_distance(kind, a, b, hi, lo, atr20):
    if kind == 3:
        return NONE
    d = 0
    if kind == 0:
        d = a
    elif kind == 1:
        d = int(round(b / 100.0 * atr20))
    else:
        d = int(round(b / 100.0 * (hi - lo)))
    if d < 1:
        d = 1
    return d


# ---------------------------------------------------------------- one trade


@njit(cache=True)
def run_trade(side, e, E, d_sl, d_tp, x, o, h, l, c, lo_t, hi_t, slip):
    """Returns (pnl ticks, exit bar, reason 0 time / 1 stop / 2 target, mae ticks <= 0)."""
    n = o.shape[0]
    stp = E - side * d_sl
    # stop: entry bar included (worst case)
    i_s = NONE
    if side == 1:
        i_s = first_le(lo_t, e, x, stp)
    else:
        i_s = first_ge(hi_t, e, x, stp)
    i_t = NONE
    tgt = 0
    if d_tp != NONE:
        tgt = E + side * d_tp
        if side == 1:
            i_t = first_ge(hi_t, e + 1, x, tgt + 1)
        else:
            i_t = first_le(lo_t, e + 1, x, tgt - 1)
    px = 0
    reason = 0
    k = 0
    if i_s != NONE and i_s <= i_t:
        k = i_s
        reason = 1
        if i_s == e:
            px = stp - side * slip
        else:
            if side == 1:
                if o[i_s] < stp:
                    px = o[i_s] - slip
                else:
                    px = stp - slip
            else:
                if o[i_s] > stp:
                    px = o[i_s] + slip
                else:
                    px = stp + slip
    elif i_t != NONE:
        k = i_t
        reason = 2
        px = tgt
    else:
        if x < n:
            k = x
            px = o[x] - side * slip
        else:
            k = n - 1
            px = c[n - 1] - side * slip
    pnl = side * (px - E)
    mae = pnl
    if reason == 1:
        mae = pnl
    else:
        last = k - 1
        if last >= e:
            if side == 1:
                worst = range_min(lo_t, e, last) - E
            else:
                worst = E - range_max(hi_t, e, last)
            if worst < mae:
                mae = worst
    if mae > 0:
        mae = 0
    return pnl, k, reason, mae


# ---------------------------------------------------------------- whole grid


@njit(cache=True)
def first_at_or_after(t, a, b, v):
    """First index in [a, b) with t >= v (t sorted), or b."""
    lo_i = a
    hi_i = b
    while lo_i < hi_i:
        m = (lo_i + hi_i) // 2
        if t[m] < v:
            lo_i = m + 1
        else:
            hi_i = m
    return lo_i


@njit(parallel=True, cache=True)
def grid(W_t, W_o, W_h, W_l, W_c, d_w0, d_w1, d_hi, d_lo, d_atr5, d_atr20,
         sig_tab, stop_tab, tgt_tab, win_ns, exit_ns, slip, pnl, ntr, side1):
    """sig_tab rows: (entry type, n trades, window index, exit index).
    pnl[sig, stop, tgt, day, mode] (mode 0 normal, 1 mirror) ; ntr[sig, stop, tgt, day] ; side1[sig, day]."""
    n_days = d_w0.shape[0]
    n_sig = sig_tab.shape[0]
    n_sl = stop_tab.shape[0]
    n_tp = tgt_tab.shape[0]
    for dd in prange(n_days):
        a = d_w0[dd]
        b = d_w1[dd]
        t = W_t[a:b]
        o = W_o[a:b]
        h = W_h[a:b]
        l = W_l[a:b]
        c = W_c[a:b]
        n = b - a
        hi = d_hi[dd]
        lo = d_lo[dd]
        atr5 = d_atr5[dd]
        atr20 = d_atr20[dd]
        lo_t = build_sparse(l, True)
        hi_t = build_sparse(h, False)
        for s in range(n_sig):
            etype = sig_tab[s, 0]
            ntrades = sig_tab[s, 1]
            w_ns = win_ns[sig_tab[s, 2]]
            x_ns = exit_ns[sig_tab[s, 3]]
            wend = first_at_or_after(t, 0, n, w_ns)
            x = first_at_or_after(t, 0, n, x_ns)
            e1, raw1, sd1 = find_entry(etype, 0, 0, wend, t, o, h, l, c, hi, lo, w_ns)
            if e1 == NONE or e1 >= x or np.isnan(atr20) or np.isnan(atr5):
                side1[s, dd] = 0
                for i in range(n_sl):
                    for j in range(n_tp):
                        pnl[s, i, j, dd, 0] = 0.0
                        pnl[s, i, j, dd, 1] = 0.0
                        ntr[s, i, j, dd] = 0
                continue
            side1[s, dd] = sd1
            sl_unit = slip
            if etype == 2:
                sl_unit = 0
            E1 = raw1 + sd1 * sl_unit
            E1m = raw1 - sd1 * sl_unit
            for i in range(n_sl):
                d_sl = stop_distance(stop_tab[i, 0], stop_tab[i, 1], stop_tab[i, 2], sd1, E1, hi, lo, atr5, atr20)
                for j in range(n_tp):
                    d_tp = target_distance(tgt_tab[j, 0], tgt_tab[j, 1], tgt_tab[j, 2], hi, lo, atr20)
                    p1, k1, r1, m1 = run_trade(sd1, e1, E1, d_sl, d_tp, x, o, h, l, c, lo_t, hi_t, slip)
                    q1, kq, rq, mq = run_trade(-sd1, e1, E1m, d_sl, d_tp, x, o, h, l, c, lo_t, hi_t, slip)
                    tot = p1
                    totm = q1
                    cnt = 1
                    if ntrades == 2 and r1 == 1 and k1 + 1 < wend:
                        e2, raw2, sd2 = find_entry(etype, -sd1, k1 + 1, wend, t, o, h, l, c, hi, lo, w_ns)
                        if e2 != NONE and e2 < x:
                            E2 = raw2 + sd2 * sl_unit
                            E2m = raw2 - sd2 * sl_unit
                            d_sl2 = stop_distance(stop_tab[i, 0], stop_tab[i, 1], stop_tab[i, 2], sd2, E2, hi, lo,
                                                  atr5, atr20)
                            p2, k2, r2, m2 = run_trade(sd2, e2, E2, d_sl2, d_tp, x, o, h, l, c, lo_t, hi_t, slip)
                            q2, kq2, rq2, mq2 = run_trade(-sd2, e2, E2m, d_sl2, d_tp, x, o, h, l, c, lo_t, hi_t, slip)
                            tot += p2
                            totm += q2
                            cnt = 2
                    pnl[s, i, j, dd, 0] = tot
                    pnl[s, i, j, dd, 1] = totm
                    ntr[s, i, j, dd] = cnt


@njit(cache=True)
def day_trades(t, o, h, l, c, hi, lo, atr5, atr20, etype, ntrades, w_ns, x_ns, st, tp, slip):
    """Detailed trades of ONE config on ONE day (for the Monte Carlo and the checks).
    Returns an array (up to 2 rows): side, entry bar, E, d_sl, pnl, exit bar, reason, mae."""
    out = np.zeros((2, 8), dtype=np.int64)
    n = t.shape[0]
    wend = first_at_or_after(t, 0, n, w_ns)
    x = first_at_or_after(t, 0, n, x_ns)
    lo_t = build_sparse(l, True)
    hi_t = build_sparse(h, False)
    e1, raw1, sd1 = find_entry(etype, 0, 0, wend, t, o, h, l, c, hi, lo, w_ns)
    if e1 == NONE or e1 >= x:
        return out[:0]
    sl_unit = slip
    if etype == 2:
        sl_unit = 0
    E1 = raw1 + sd1 * sl_unit
    d_sl = stop_distance(st[0], st[1], st[2], sd1, E1, hi, lo, atr5, atr20)
    d_tp = target_distance(tp[0], tp[1], tp[2], hi, lo, atr20)
    p1, k1, r1, m1 = run_trade(sd1, e1, E1, d_sl, d_tp, x, o, h, l, c, lo_t, hi_t, slip)
    out[0, 0] = sd1
    out[0, 1] = e1
    out[0, 2] = E1
    out[0, 3] = d_sl
    out[0, 4] = p1
    out[0, 5] = k1
    out[0, 6] = r1
    out[0, 7] = m1
    if ntrades == 2 and r1 == 1 and k1 + 1 < wend:
        e2, raw2, sd2 = find_entry(etype, -sd1, k1 + 1, wend, t, o, h, l, c, hi, lo, w_ns)
        if e2 != NONE and e2 < x:
            E2 = raw2 + sd2 * sl_unit
            d_sl2 = stop_distance(st[0], st[1], st[2], sd2, E2, hi, lo, atr5, atr20)
            p2, k2, r2, m2 = run_trade(sd2, e2, E2, d_sl2, d_tp, x, o, h, l, c, lo_t, hi_t, slip)
            out[1, 0] = sd2
            out[1, 1] = e2
            out[1, 2] = E2
            out[1, 3] = d_sl2
            out[1, 4] = p2
            out[1, 5] = k2
            out[1, 6] = r2
            out[1, 7] = m2
            return out
    return out[:1]
