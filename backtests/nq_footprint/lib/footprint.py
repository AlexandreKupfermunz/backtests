"""
Footprint of 2 min candles rebuilt from range bars (pre-registration 'footprint').

A range bar gives O, H, L, C (ticks), its total bid volume and ask volume, but NOT the volume at each price.
The volume of each bar is spread over its price levels with one of these methods:
    0 = M1 uniform      : bid and ask volume spread evenly over the levels L..H
    1 = M2 path         : path O -> extreme opposite to C -> C, volume by number of passages per level,
                          bid / ask at the bar's ratio on every level
    2 = M3 path + side  : same path, bid volume on the down leg, ask volume on the up leg
                          (an empty leg spreads its volume over all levels)
    3 = REF             : 1 tick bars (ES_1R): bid volume at the low level, ask volume at the high level

Rows: r = 1 tick or 4 ticks (rows aligned on multiples of 4 ticks).
Features of one candle and one row size are written in a float array, see feature_columns().
"""
import numpy as np
from numba import njit

VA_LIST = np.array([0.5, 0.6, 0.7, 0.8])
ROW_SIZES = [1, 4]
IMB_MIN_VOL = 10.0
MAX_LEVELS = 4000
SEC = 1_000_000_000
MIN = 60 * SEC


def feature_columns():
    """Names of the per-row-size feature columns (same order as fill_row_features)."""
    cols = ["poc_lo", "poc_hi"]
    for v in [50, 60, 70, 80]:
        p = "va%d_" % v
        cols += [p + "lo", p + "hi", p + "vol", p + "delta", p + "imb_buy3", p + "imb_sell3", p + "imb_buy4",
                 p + "imb_sell4"]
    cols += ["lw_vol", "lw_delta", "uw_vol", "uw_delta", "ext_lo1", "ext_lo2", "ext_hi1", "ext_hi2"]
    for z in ["c", "lw", "uw"]:
        cols += [z + "_imb_buy3", z + "_imb_sell3", z + "_imb_buy4", z + "_imb_sell4"]
    return cols


N_ROW_FEAT = len(feature_columns())


@njit(cache=True)
def add_bar(method, o, h, l, c, bv, av, base, bid, ask):
    """Spread one bar's volume on the level arrays (index = tick - base)."""
    n = h - l + 1
    if n <= 0:
        return
    if method == 3:
        if h == l:
            bid[l - base] += bv
            ask[l - base] += av
        else:
            bid[l - base] += bv
            ask[h - base] += av
        return
    if method == 0:
        for p in range(l, h + 1):
            bid[p - base] += bv / n
            ask[p - base] += av / n
        return
    if o < l or o > h:
        for p in range(l, h + 1):
            bid[p - base] += bv / n
            ask[p - base] += av / n
        return
    # path O -> far extreme -> C
    up_close = True
    if c == l and c != h:
        up_close = False
    if c != h and c != l:
        # close not at an extreme (very rare): uniform
        for p in range(l, h + 1):
            bid[p - base] += bv / n
            ask[p - base] += av / n
        return
    if method == 1:
        visits = np.zeros(n)
        total = 0.0
        if up_close:
            for p in range(o, l - 1, -1):
                visits[p - l] += 1.0
                total += 1.0
            for p in range(l + 1, h + 1):
                visits[p - l] += 1.0
                total += 1.0
        else:
            for p in range(o, h + 1):
                visits[p - l] += 1.0
                total += 1.0
            for p in range(h - 1, l - 1, -1):
                visits[p - l] += 1.0
                total += 1.0
        for p in range(l, h + 1):
            w = visits[p - l] / total
            bid[p - base] += bv * w
            ask[p - base] += av * w
        return
    # method 2: bid on the down leg, ask on the up leg
    if up_close:
        # down leg o -> l (bid), up leg l -> h (ask)
        if o == l:
            for p in range(l, h + 1):
                bid[p - base] += bv / n
        else:
            k = o - l + 1
            for p in range(l, o + 1):
                bid[p - base] += bv / k
        for p in range(l, h + 1):
            ask[p - base] += av / n
    else:
        # up leg o -> h (ask), down leg h -> l (bid)
        if o == h:
            for p in range(l, h + 1):
                ask[p - base] += av / n
        else:
            k = h - o + 1
            for p in range(o, h + 1):
                ask[p - base] += av / k
        for p in range(l, h + 1):
            bid[p - base] += bv / n


@njit(cache=True)
def fill_row_features(bid_t, ask_t, base, nlev, r, O, H, L, C, out, col0):
    """Features of one candle for row size r, written in out[col0 : col0 + N_ROW_FEAT]."""
    row0 = (base // r)
    row1 = ((base + nlev - 1) // r)
    nr = row1 - row0 + 1
    bid = np.zeros(nr)
    ask = np.zeros(nr)
    for i in range(nlev):
        rr = (base + i) // r - row0
        bid[rr] += bid_t[i]
        ask[rr] += ask_t[i]
    vol = bid + ask
    total = vol.sum()
    for k in range(N_ROW_FEAT_NB):
        out[col0 + k] = np.nan
    if total <= 0:
        return
    body_lo = min(O, C)
    body_hi = max(O, C)
    mid2 = H + L                      # 2 x mid, in ticks
    # POC: max volume, tie -> closest to mid, then lower
    poc = 0
    best = -1.0
    best_dist = 1e18
    for i in range(nr):
        center2 = 2 * (row0 + i) * r + (r - 1)
        dist = abs(center2 - mid2)
        if vol[i] > best + 1e-9:
            best = vol[i]
            poc = i
            best_dist = dist
        elif abs(vol[i] - best) <= 1e-9:
            if dist < best_dist:
                poc = i
                best_dist = dist
    out[col0 + 0] = (row0 + poc) * r
    out[col0 + 1] = (row0 + poc) * r + r - 1
    # imbalances per row (buy at i vs bid i-1 ; sell at i vs ask i+1)
    buy3 = np.zeros(nr)
    buy4 = np.zeros(nr)
    sell3 = np.zeros(nr)
    sell4 = np.zeros(nr)
    for i in range(nr):
        if i >= 1 and ask[i] >= IMB_MIN_VOL_NB:
            if ask[i] >= 3.0 * bid[i - 1]:
                buy3[i] = 1.0
            if ask[i] >= 4.0 * bid[i - 1]:
                buy4[i] = 1.0
        if i <= nr - 2 and bid[i] >= IMB_MIN_VOL_NB:
            if bid[i] >= 3.0 * ask[i + 1]:
                sell3[i] = 1.0
            if bid[i] >= 4.0 * ask[i + 1]:
                sell4[i] = 1.0
    # value areas
    for vi in range(4):
        target = VA_LIST_NB[vi] * total
        lo = poc
        hi = poc
        acc = vol[poc]
        while acc < target - 1e-9:
            up = -1.0
            dn = -1.0
            if hi + 1 < nr:
                up = vol[hi + 1]
            if lo - 1 >= 0:
                dn = vol[lo - 1]
            if up < 0 and dn < 0:
                break
            if up >= dn:
                hi += 1
                acc += up
            else:
                lo -= 1
                acc += dn
        c0 = col0 + 2 + vi * 8
        out[c0 + 0] = (row0 + lo) * r
        out[c0 + 1] = (row0 + hi) * r + r - 1
        out[c0 + 2] = acc
        dsum = 0.0
        b3 = 0.0
        s3 = 0.0
        b4 = 0.0
        s4 = 0.0
        for i in range(lo, hi + 1):
            dsum += ask[i] - bid[i]
            b3 += buy3[i]
            s3 += sell3[i]
            b4 += buy4[i]
            s4 += sell4[i]
        out[c0 + 3] = dsum
        out[c0 + 4] = b3
        out[c0 + 5] = s3
        out[c0 + 6] = b4
        out[c0 + 7] = s4
    # wicks, extremes, imbalances by zone
    lw_v = 0.0
    lw_d = 0.0
    uw_v = 0.0
    uw_d = 0.0
    z = np.zeros(12)
    for i in range(nr):
        top = (row0 + i) * r + r - 1
        bot = (row0 + i) * r
        in_lw = top < body_lo
        in_uw = bot > body_hi
        z[0] += buy3[i]
        z[1] += sell3[i]
        z[2] += buy4[i]
        z[3] += sell4[i]
        if in_lw:
            lw_v += vol[i]
            lw_d += ask[i] - bid[i]
            z[4] += buy3[i]
            z[5] += sell3[i]
            z[6] += buy4[i]
            z[7] += sell4[i]
        if in_uw:
            uw_v += vol[i]
            uw_d += ask[i] - bid[i]
            z[8] += buy3[i]
            z[9] += sell3[i]
            z[10] += buy4[i]
            z[11] += sell4[i]
    c0 = col0 + 34
    out[c0 + 0] = lw_v
    out[c0 + 1] = lw_d
    out[c0 + 2] = uw_v
    out[c0 + 3] = uw_d
    out[c0 + 4] = vol[0]
    if nr >= 2:
        out[c0 + 5] = vol[0] + vol[1]
        out[c0 + 7] = vol[nr - 1] + vol[nr - 2]
    else:
        out[c0 + 5] = vol[0]
        out[c0 + 7] = vol[nr - 1]
    out[c0 + 6] = vol[nr - 1]
    for k in range(12):
        out[c0 + 8 + k] = z[k]


N_ROW_FEAT_NB = N_ROW_FEAT
VA_LIST_NB = VA_LIST
IMB_MIN_VOL_NB = IMB_MIN_VOL


@njit(cache=True)
def candle_block(ts, o, h, l, c, bv, av, starts, method, feat_mask, out_base, out_feat):
    """
    For each candle start time (ns, sorted): bars whose START is in [start, start + 2 min).
    out_base[k] = start, O, H, L, C, volume, delta (exact), n_bars
    out_feat[k] = features for r = 1 then r = 4 (only if feat_mask[k])
    """
    n_c = starts.shape[0]
    a_all = np.searchsorted(ts, starts)
    b_all = np.searchsorted(ts, starts + 2 * MIN)
    bid_t = np.zeros(MAX_LEVELS)
    ask_t = np.zeros(MAX_LEVELS)
    for k in range(n_c):
        a = a_all[k]
        b = b_all[k]
        out_base[k, 0] = starts[k]
        if b <= a:
            for q in range(1, 8):
                out_base[k, q] = np.nan
            continue
        O = o[a]
        C = c[b - 1]
        H = h[a]
        L = l[a]
        vol = 0.0
        dl = 0.0
        for i in range(a, b):
            if h[i] > H:
                H = h[i]
            if l[i] < L:
                L = l[i]
            vol += bv[i] + av[i]
            dl += av[i] - bv[i]
        out_base[k, 1] = O
        out_base[k, 2] = H
        out_base[k, 3] = L
        out_base[k, 4] = C
        out_base[k, 5] = vol
        out_base[k, 6] = dl
        out_base[k, 7] = b - a
        if not feat_mask[k]:
            continue
        nlev = H - L + 1
        if nlev > MAX_LEVELS:
            continue
        for i in range(nlev):
            bid_t[i] = 0.0
            ask_t[i] = 0.0
        for i in range(a, b):
            add_bar(method, o[i], h[i], l[i], c[i], float(bv[i]), float(av[i]), L, bid_t, ask_t)
        fill_row_features(bid_t, ask_t, L, nlev, 1, O, H, L, C, out_feat[k], 0)
        fill_row_features(bid_t, ask_t, L, nlev, 4, O, H, L, C, out_feat[k], N_ROW_FEAT_NB)
