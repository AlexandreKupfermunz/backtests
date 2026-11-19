"""
Exit engine of the footprint study (pre-registration 'exits'). Works on the NQ range bars of one day.

For each candidate (signal candle, side) and each of the 180 exit slots, the trade is simulated on the bars:
    entry  : first bar starting at candle close + delay, at its open +/- slip ticks
    stop   : first bar whose low (long) reaches the stop ; fill at min(stop, bar open) - slip
    target : first bar whose high (long) passes the target by >= tt ticks (1 by default) ; fill at the target
    time / flat : first bar starting at decision time + delay, at its open -/+ slip
    stop and target in the same bar -> stop first
The MIRROR trade (null test) uses the same entry bar, the opposite side and the same distances.
Prices in ticks; PnL returned in NQ points for 1 contract, net of the commission (0.75 point for 1.50 $ on MNQ).

"first bar with low <= v from index i" is answered in O(log n) with a sparse table of minima.
"""
import numpy as np
from numba import njit

NONE = 1 << 30
COMMISSION_PTS = 0.75
TICK = 0.25

# exit slot table: columns type, a, b, c (meaning depends on the type), cap (candles, 0 = none)
#   1 fixed     a = SL ticks, b = TP ticks
#   2 atr       a = SL x100 ATR, b = TP x100 ATR
#   3 candle+R  a = offset ticks below the candle low, b = target R x100 (0 = none)
#   4 poc+R     a = row size index (0: 1 tick, 1: 4 ticks), b = target R x100 (0 = none)
#   5 trail atr a = distance x100 ATR
#   6 trail pts a = distance ticks
#   7 trail candle  b = target R x100 (0 = none)
#   8 BE candle  stop 1 tick under the candle, breakeven after +1R, b = target R x100 (0 = none)
#   9 BE atr     stop 1 ATR, breakeven after +1 ATR, b = target ATR x100 (0 = none)
#  10 time      a = candles (0 = end of session), c = 1 if a 2 ATR stop is used


def exit_table():
    """List of (type, a, b, c, cap, label, grid i1, grid i2, family) for the 180 slots."""
    rows = []
    tp_pts = [5, 10, 15, 20, 30, 50]
    sl_pts = [5, 10, 15, 20, 30]
    tp_atr = [0.5, 1.0, 1.5, 2.0, 3.0, 5.0]
    sl_atr = [0.5, 1.0, 1.5, 2.0, 3.0]
    for cap in [0, 15]:
        for i, tp in enumerate(tp_pts):
            for j, sl in enumerate(sl_pts):
                fam = "T1_fixe"
                if cap > 0:
                    fam = "T10_fixe_30min"
                rows.append((1, sl * 4, tp * 4, 0, cap, "%s TP %d SL %d pts" % (fam, tp, sl), i, j, fam))
        for i, tp in enumerate(tp_atr):
            for j, sl in enumerate(sl_atr):
                fam = "T2_atr"
                if cap > 0:
                    fam = "T10_atr_30min"
                rows.append((2, int(round(sl * 100)), int(round(tp * 100)), 0, cap,
                             "%s TP %.1f SL %.1f ATR" % (fam, tp, sl), i, j, fam))
    targets_r = [100, 150, 200, 300, 500, 0]
    for j, off in enumerate([1, 4]):
        for i, tr in enumerate(targets_r):
            rows.append((3, off, tr, 0, 0, "T3_bougie_R off %d tick TP %s" % (off, tr / 100 if tr else "none"), i, j,
                         "T3_bougie_R"))
    for j in range(2):
        for i, tr in enumerate(targets_r):
            rows.append((4, j, tr, 0, 0, "T4_poc_R row %d TP %s" % ([1, 4][j], tr / 100 if tr else "none"), i, 0,
                         "T4_poc_R_row%d" % [1, 4][j]))
    for i, m in enumerate([50, 100, 150, 200, 300]):
        rows.append((5, m, 0, 0, 0, "T5_trailing_atr %.1f ATR" % (m / 100), i, 0, "T5_trailing_atr"))
    for i, p in enumerate([5, 10, 15, 20, 30]):
        rows.append((6, p * 4, 0, 0, 0, "T6_trailing_points %d" % p, i, 0, "T6_trailing_points"))
    for i, tr in enumerate([200, 300, 0]):
        rows.append((7, 0, tr, 0, 0, "T7_trailing_bougie TP %s" % (tr / 100 if tr else "none"), i, 0,
                     "T7_trailing_bougie"))
    for i, tr in enumerate([200, 300, 500, 0]):
        rows.append((8, 0, tr, 0, 0, "T8_breakeven_bougie TP %s R" % (tr / 100 if tr else "none"), i, 0,
                     "T8_breakeven_bougie"))
    for i, tr in enumerate([200, 300, 0]):
        rows.append((9, 0, tr, 0, 0, "T8_breakeven_atr TP %s ATR" % (tr / 100 if tr else "none"), i, 0,
                     "T8_breakeven_atr"))
    for j, cat in enumerate([0, 1]):
        for i, n in enumerate([1, 2, 3, 5, 10, 15, 30, 0]):
            rows.append((10, n, 0, cat, 0, "T9_temps %s candles stop2ATR %d" % (n if n else "end", cat), i, j,
                         "T9_temps"))
    return rows


@njit(cache=True)
def build_sparse(x, is_min):
    n = x.shape[0]
    K = 1
    while (1 << K) <= n:
        K += 1
    tab = np.empty((K, n), dtype=np.int32)
    tab[0, :] = x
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
    """First index i in [start, end) with x[i] <= v (sparse table of minima), or NONE."""
    if start >= end:
        return NONE
    i = start
    K = tab.shape[0]
    for k in range(K - 1, -1, -1):
        step = 1 << k
        if i + step <= end:
            if tab[k, i] > v:
                i += step
    if i < end:
        if tab[0, i] <= v:
            return i
    return NONE


@njit(cache=True)
def first_ge(tab, start, end, v):
    """First index i in [start, end) with x[i] >= v (sparse table of maxima), or NONE."""
    if start >= end:
        return NONE
    i = start
    K = tab.shape[0]
    for k in range(K - 1, -1, -1):
        step = 1 << k
        if i + step <= end:
            if tab[k, i] < v:
                i += step
    if i < end:
        if tab[0, i] >= v:
            return i
    return NONE


@njit(cache=True)
def stop_fill(side, o_i, stop, slip):
    if side > 0:
        if o_i < stop:
            return o_i - slip
        return stop - slip
    if o_i > stop:
        return o_i + slip
    return stop + slip


@njit(cache=True)
def run_stop_target(side, E, e, end, flat_i, stop, target, lo_t, hi_t, o, slip, tt):
    """Stop (may be NONE) and target (NONE = no target, filled only if the price passes it by tt ticks).
    Returns exit bar index and exit price."""
    if side > 0:
        i_s = NONE
        if stop != NONE:
            i_s = first_le(lo_t, e, end, stop)
        i_t = NONE
        if target != NONE:
            i_t = first_ge(hi_t, e, end, target + tt)
    else:
        i_s = NONE
        if stop != NONE:
            i_s = first_ge(hi_t, e, end, stop)
        i_t = NONE
        if target != NONE:
            i_t = first_le(lo_t, e, end, target - tt)
    if i_s != NONE and i_s <= i_t:
        return i_s, stop_fill(side, o[i_s], stop, slip)
    if i_t != NONE:
        return i_t, target
    if end < flat_i:
        return end, o[end] - side * slip
    return flat_i, o[flat_i] - side * slip


@njit(cache=True)
def run_trailing(side, E, e, flat_i, dist, lo_t, hi_t, o, h, l, slip):
    """Trailing stop at `dist` ticks from the best price of the bars already finished."""
    peak = E
    pos = e
    while True:
        if side > 0:
            stop = peak - dist
            i_s = first_le(lo_t, pos, flat_i, stop)
            j = first_ge(hi_t, pos, flat_i, peak + 1)
        else:
            stop = peak + dist
            i_s = first_ge(hi_t, pos, flat_i, stop)
            j = first_le(lo_t, pos, flat_i, peak - 1)
        if i_s != NONE and i_s <= j:
            return i_s, stop_fill(side, o[i_s], stop, slip)
        if j == NONE:
            return flat_i, o[flat_i] - side * slip
        if side > 0:
            peak = h[j]
        else:
            peak = l[j]
        pos = j + 1


@njit(cache=True)
def run_candle_trailing(side, E, e, flat_i, stop0, target, cand_close_bar, k0, cand_lo, cand_hi, lo_t, hi_t, o, slip,
                        tt):
    """Stop under the previous candle (long), updated at each candle close, never loosened."""
    stop = stop0
    seg_start = e
    m = k0 + 1
    while True:
        if m < cand_close_bar.shape[0]:
            seg_end = cand_close_bar[m]
        else:
            seg_end = flat_i
        if seg_end > flat_i:
            seg_end = flat_i
        if seg_end < seg_start:
            seg_end = seg_start
        i_x, px = run_stop_target(side, E, seg_start, seg_end, flat_i, stop, target, lo_t, hi_t, o, slip, tt)
        if i_x < seg_end:
            return i_x, px
        if seg_end >= flat_i:
            return flat_i, o[flat_i] - side * slip
        # candle m is finished: move the stop
        if side > 0:
            if cand_lo[m] - 1 > stop:
                stop = cand_lo[m] - 1
        else:
            if cand_hi[m] + 1 < stop:
                stop = cand_hi[m] + 1
        seg_start = seg_end
        m += 1


@njit(cache=True)
def run_breakeven(side, E, e, flat_i, stop0, trigger, target, lo_t, hi_t, o, slip, tt):
    """Stop stop0 ; once the price reaches E + trigger (long), the stop moves to E from the next bar."""
    if side > 0:
        t1 = first_ge(hi_t, e, flat_i, E + trigger)
    else:
        t1 = first_le(lo_t, e, flat_i, E - trigger)
    if t1 == NONE:
        return run_stop_target(side, E, e, flat_i, flat_i, stop0, target, lo_t, hi_t, o, slip, tt)
    i_x, px = run_stop_target(side, E, e, t1 + 1, flat_i, stop0, target, lo_t, hi_t, o, slip, tt)
    if i_x <= t1:
        return i_x, px
    return run_stop_target(side, E, t1 + 1, flat_i, flat_i, E, target, lo_t, hi_t, o, slip, tt)


@njit(cache=True)
def candidate_outcomes(side, mirror_side, e, flat_i, k0, atr_t, cand_lo_sig, cand_hi_sig, poc_lo_r, poc_hi_r,
                       cand_close_bar, cand_lo, cand_hi, ex, o, h, l, lo_t, hi_t, ts, day0, slip, tt,
                       out_pnl, out_t):
    """
    All exit slots for one candidate. Distances come from the ORIGINAL side; the mirror uses the same distances.
    out_pnl[mode, slot] (points, net) and out_t[mode, slot] (exit time in seconds after the day's midnight).
    """
    n_slots = ex.shape[0]
    for mode in range(2):
        if mode == 0:
            s = side
        else:
            s = mirror_side
        E = o[e] + s * slip
        E0 = o[e] + side * slip              # original entry (for the distances)
        for q in range(n_slots):
            typ = ex[q, 0]
            a = ex[q, 1]
            b = ex[q, 2]
            c = ex[q, 3]
            cap = ex[q, 4]
            end = flat_i
            if cap > 0:
                kc = k0 + cap
                if kc < cand_close_bar.shape[0]:
                    if cand_close_bar[kc] < end:
                        end = cand_close_bar[kc]
            stop = NONE
            target = NONE
            if typ == 1 or typ == 2 or typ == 3 or typ == 4:
                if typ == 1:
                    d_s = a
                    d_t = b
                elif typ == 2:
                    d_s = max(1, int(round(a / 100.0 * atr_t)))
                    d_t = max(1, int(round(b / 100.0 * atr_t)))
                elif typ == 3:
                    if side > 0:
                        d_s = E0 - (cand_lo_sig - a)
                    else:
                        d_s = (cand_hi_sig + a) - E0
                    if d_s < 1:
                        d_s = 1
                    d_t = NONE
                    if b > 0:
                        d_t = max(1, int(round(b / 100.0 * d_s)))
                else:
                    if side > 0:
                        d_s = E0 - (poc_lo_r[a] - 1)
                    else:
                        d_s = (poc_hi_r[a] + 1) - E0
                    if d_s < 1:
                        d_s = 1
                    d_t = NONE
                    if b > 0:
                        d_t = max(1, int(round(b / 100.0 * d_s)))
                stop = E - s * d_s
                if d_t != NONE:
                    target = E + s * d_t
                i_x, px = run_stop_target(s, E, e, end, flat_i, stop, target, lo_t, hi_t, o, slip, tt)
            elif typ == 5 or typ == 6:
                if typ == 5:
                    dist = max(1, int(round(a / 100.0 * atr_t)))
                else:
                    dist = a
                i_x, px = run_trailing(s, E, e, flat_i, dist, lo_t, hi_t, o, h, l, slip)
            elif typ == 7:
                if side > 0:
                    d_s = E0 - (cand_lo_sig - 1)
                else:
                    d_s = (cand_hi_sig + 1) - E0
                if d_s < 1:
                    d_s = 1
                if b > 0:
                    target = E + s * max(1, int(round(b / 100.0 * d_s)))
                # mirror: trail on the opposite extremes
                if s > 0:
                    i_x, px = run_candle_trailing(s, E, e, flat_i, E - d_s, target, cand_close_bar, k0, cand_lo,
                                                  cand_hi, lo_t, hi_t, o, slip, tt)
                else:
                    i_x, px = run_candle_trailing(s, E, e, flat_i, E + d_s, target, cand_close_bar, k0, cand_lo,
                                                  cand_hi, lo_t, hi_t, o, slip, tt)
            elif typ == 8 or typ == 9:
                if typ == 8:
                    if side > 0:
                        d_s = E0 - (cand_lo_sig - 1)
                    else:
                        d_s = (cand_hi_sig + 1) - E0
                    if d_s < 1:
                        d_s = 1
                    trig = d_s
                    if b > 0:
                        target = E + s * max(1, int(round(b / 100.0 * d_s)))
                else:
                    d_s = max(1, int(round(atr_t)))
                    trig = d_s
                    if b > 0:
                        target = E + s * max(1, int(round(b / 100.0 * atr_t)))
                i_x, px = run_breakeven(s, E, e, flat_i, E - s * d_s, trig, target, lo_t, hi_t, o, slip, tt)
            else:
                end_t = flat_i
                if a > 0:
                    kc = k0 + a
                    if kc < cand_close_bar.shape[0]:
                        if cand_close_bar[kc] < end_t:
                            end_t = cand_close_bar[kc]
                if c == 1:
                    stop = E - s * max(1, int(round(2.0 * atr_t)))
                i_x, px = run_stop_target(s, E, e, end_t, flat_i, stop, NONE, lo_t, hi_t, o, slip, tt)
            out_pnl[mode, q] = s * (px - E) * TICK - COMMISSION_PTS
            out_t[mode, q] = (ts[i_x] - day0) // 1_000_000_000
