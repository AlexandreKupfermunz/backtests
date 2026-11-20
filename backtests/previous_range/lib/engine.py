"""
Exit engine of the "previous range" study (pre-registration 'exits'). Works on the bars of one open.

363 exit slots = 11 targets x 11 stops x 3 time limits (some slots are impossible, they stay NaN):
    targets (distance from the entry, toward the reference range):
        edge (touch the reference range), mid (its middle), far (its far side),
        25 / 50 / 75 % of the way to the edge, 0.05 / 0.1 / 0.2 / 0.3 D, none
    stops: 0.05 / 0.1 / 0.2 / 0.3 / 0.5 D, 0.5 / 1 / 2 / 3 x the target distance (R:R 2, 1, 0.5, 0.33),
           other side of the current opening range + 1 tick ('structure', not for the 'open' mode), none
    time limit: flat of the session, 60 min, 120 min after the entry

Fills (same prudent rules as the earlier studies):
    entry  : open of the entry bar +/- slip ticks
    stop   : first bar whose low (long) reaches the stop ; fill at min(stop, bar open) - slip
    target : first bar whose high (long) passes the target by 1 tick ; fill at the target
    time   : open of the first bar after the limit -/+ slip
    stop and target in the same bar -> stop first
The MIRROR trade (null test) uses the same entry bar, the opposite side and the same distances.
PnL in ticks of the data, net of the commission (in ticks).
"""
import numpy as np
from numba import njit

NONE = 1 << 30

TP_LIST = [(1, 0, "edge"), (2, 0, "middle"), (3, 0, "other edge"), (4, 25, "25 % of the way"), (4, 50, "50 % of the way"),
           (4, 75, "75 % of the way"), (5, 50, "0.05 D"), (5, 100, "0.1 D"), (5, 200, "0.2 D"), (5, 300, "0.3 D"),
           (0, 0, "none")]
SL_LIST = [(1, 50, "0.05 D"), (1, 100, "0.1 D"), (1, 200, "0.2 D"), (1, 300, "0.3 D"), (1, 500, "0.5 D"),
           (2, 50, "0.5 x target"), (2, 100, "1 x target"), (2, 200, "2 x target"), (2, 300, "3 x target"),
           (3, 0, "structure"), (0, 0, "none")]
TIME_LIST = [(0, "flat"), (1, "60 min"), (2, "120 min")]


def exit_table():
    """List of (slot, tp index, sl index, time index, label, tp family, sl family, possible)."""
    rows = []
    for ti, tp in enumerate(TP_LIST):
        for si, sl in enumerate(SL_LIST):
            for mi, tm in enumerate(TIME_LIST):
                q = (ti * len(SL_LIST) + si) * len(TIME_LIST) + mi
                possible = not (sl[0] == 2 and tp[0] == 0)
                rows.append((q, ti, si, mi, "TP %s | SL %s | %s" % (tp[2], sl[2], tm[1]), tp[2], sl[2], tm[1], possible))
    return rows


def tables():
    tp = np.array([[a, b] for a, b, _ in TP_LIST], dtype=np.int64)
    sl = np.array([[a, b] for a, b, _ in SL_LIST], dtype=np.int64)
    return tp, sl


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
def tp_distance(kind, val, side, E, ref_hi, ref_lo, D):
    if kind == 0:
        return NONE
    if side < 0:
        edge = E - ref_hi
    else:
        edge = ref_lo - E
    if edge < 1:
        edge = 1
    if kind == 1:
        d = edge
    elif kind == 2:
        mid = (ref_hi + ref_lo) // 2
        if side < 0:
            d = E - mid
        else:
            d = mid - E
    elif kind == 3:
        if side < 0:
            d = E - ref_lo
        else:
            d = ref_hi - E
    elif kind == 4:
        d = int(round(val / 100.0 * edge))
    else:
        d = int(round(val / 1000.0 * D))
    if d < 1:
        d = 1
    return d


@njit(cache=True)
def sl_distance(kind, val, side, E, d_tp, struct_px, D):
    if kind == 0:
        return NONE
    if kind == 1:
        d = int(round(val / 1000.0 * D))
    elif kind == 2:
        if d_tp == NONE:
            return -1
        d = int(round(val / 100.0 * d_tp))
    else:
        if struct_px < 0:
            return -1
        if side < 0:
            d = int(struct_px) - E
        else:
            d = E - int(struct_px)
    if d < 1:
        d = 1
    return d


@njit(cache=True)
def window_outcomes(o, h, l, w0, ev_e, ev_side, ev_E0, ev_refhi, ev_reflo, ev_struct, ev_D, ev_flat, ev_end60,
                    ev_end120, tp_tab, sl_tab, slip, comm, out):
    """All events of one open. Bar arrays are the window [w0, ...); event indices are global.
    out[event, mode, slot] = PnL in ticks (NaN if the slot is impossible)."""
    lo_t = build_sparse(l, True)
    hi_t = build_sparse(h, False)
    n_tp = tp_tab.shape[0]
    n_sl = sl_tab.shape[0]
    for q in range(ev_e.shape[0]):
        e = ev_e[q] - w0
        ends = np.empty(3, dtype=np.int64)
        ends[0] = ev_flat[q] - w0
        ends[1] = ev_end60[q] - w0
        ends[2] = ev_end120[q] - w0
        side0 = ev_side[q]
        E_orig = ev_E0[q] + side0 * slip
        for mode in range(2):
            if mode == 0:
                s = side0
            else:
                s = -side0
            E = ev_E0[q] + s * slip
            for ti in range(n_tp):
                d_tp = tp_distance(tp_tab[ti, 0], tp_tab[ti, 1], side0, E_orig, ev_refhi[q], ev_reflo[q], ev_D[q])
                i_t = NONE
                tgt = 0
                if d_tp != NONE:
                    tgt = E + s * d_tp
                    if s > 0:
                        i_t = first_ge(hi_t, e, ends[0], tgt + 1)
                    else:
                        i_t = first_le(lo_t, e, ends[0], tgt - 1)
                for si in range(n_sl):
                    d_sl = sl_distance(sl_tab[si, 0], sl_tab[si, 1], side0, E_orig, d_tp, ev_struct[q], ev_D[q])
                    base = (ti * n_sl + si) * 3
                    if d_sl == -1:
                        for mi in range(3):
                            out[q, mode, base + mi] = np.nan
                        continue
                    i_s = NONE
                    stp = 0
                    if d_sl != NONE:
                        stp = E - s * d_sl
                        if s > 0:
                            i_s = first_le(lo_t, e, ends[0], stp)
                        else:
                            i_s = first_ge(hi_t, e, ends[0], stp)
                    for mi in range(3):
                        end = ends[mi]
                        px = 0
                        if i_s != NONE and i_s < end and i_s <= i_t:
                            if s > 0:
                                px = min(stp, o[i_s]) - slip
                            else:
                                px = max(stp, o[i_s]) + slip
                        elif i_t != NONE and i_t < end:
                            px = tgt
                        else:
                            px = o[end] - s * slip
                        out[q, mode, base + mi] = s * (px - E) - comm
