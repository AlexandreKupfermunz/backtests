"""
Candles of t minutes and their footprint (volume bid / ask at every price, rows of 1 tick).

Range bars do not give the volume at each price. We spread the volume of each bar on its price levels:
    M2  (NQ, 4 tick bars) : path O -> extreme opposite to C -> C. Volume by number of passages per level.
                            Bid / ask at the ratio of the bar on every level. (Method chosen in nq_footprint.)
    REF (ES, 1 tick bars) : bid volume at the low level, ask volume at the high level (almost exact).

A bar belongs to the candle that contains its START time. Candles are anchored on the New York clock
(hh:00, hh:0t, ...).

Output of build_candles (one row per candle):
    start (ns), O, H, L, C (ticks), vol, delta, prof_off (offset of the profile in the flat arrays)
    prof_bid, prof_ask : flat arrays, candle k uses [prof_off[k], prof_off[k] + H - L + 1), level L first.
"""
import numpy as np
from numba import njit

MIN_NS = 60 * 1_000_000_000


@njit(cache=True)
def add_bar(method, o, h, l, c, bv, av, base, bid, ask):
    """Spread the volume of one bar on bid[] / ask[] (index = tick - base). method 1 = M2, 3 = REF."""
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
    # M2: path O -> far extreme -> C
    uniform = False
    if o < l or o > h:
        uniform = True
    if c != h and c != l:
        uniform = True
    if uniform:
        for p in range(l, h + 1):
            bid[p - base] += bv / n
            ask[p - base] += av / n
        return
    up_close = True
    if c == l and c != h:
        up_close = False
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


@njit(cache=True)
def _candle_bounds(key):
    n = len(key)
    starts = [0]
    for i in range(1, n):
        if key[i] != key[i - 1]:
            starts.append(i)
    out = np.empty(len(starts) + 1, np.int64)
    for k in range(len(starts)):
        out[k] = starts[k]
    out[len(starts)] = n
    return out


@njit(cache=True)
def _fill(bounds, o, h, l, c, bv, av, method, O, H, L, C, V, D, off):
    nc = len(bounds) - 1
    total_levels = 0
    for k in range(nc):
        a = bounds[k]
        b = bounds[k + 1]
        hi = h[a]
        lo = l[a]
        vol = 0.0
        dl = 0.0
        for j in range(a, b):
            if h[j] > hi:
                hi = h[j]
            if l[j] < lo:
                lo = l[j]
            vol += bv[j] + av[j]
            dl += av[j] - bv[j]
        O[k] = o[a]
        C[k] = c[b - 1]
        H[k] = hi
        L[k] = lo
        V[k] = vol
        D[k] = dl
        off[k] = total_levels
        total_levels += hi - lo + 1
    off[nc] = total_levels
    pbid = np.zeros(total_levels)
    pask = np.zeros(total_levels)
    for k in range(nc):
        a = bounds[k]
        b = bounds[k + 1]
        base = L[k]
        seg_b = pbid[off[k]:off[k + 1]]
        seg_a = pask[off[k]:off[k + 1]]
        for j in range(a, b):
            add_bar(method, o[j], h[j], l[j], c[j], float(bv[j]), float(av[j]), base, seg_b, seg_a)
    return pbid, pask


def build_candles(ts, o, h, l, c, bv, av, t_min, method):
    """ts: New York wall clock in ns (sorted). Returns a dict of numpy arrays (see module doc)."""
    if method == "REF":
        m = 3
    else:
        m = 1
    key = ts // (t_min * MIN_NS)
    bounds = _candle_bounds(key)
    nc = len(bounds) - 1
    O = np.empty(nc, np.int32)
    H = np.empty(nc, np.int32)
    L = np.empty(nc, np.int32)
    C = np.empty(nc, np.int32)
    V = np.empty(nc)
    D = np.empty(nc)
    off = np.empty(nc + 1, np.int64)
    pbid, pask = _fill(bounds, o, h, l, c, bv, av, m, O, H, L, C, V, D, off)
    start = key[bounds[:-1]] * (t_min * MIN_NS)
    return {"start": start, "O": O, "H": H, "L": L, "C": C, "vol": V, "delta": D, "prof_off": off,
            "prof_bid": pbid.astype(np.float32), "prof_ask": pask.astype(np.float32)}


def candle_profile(cd, k):
    """(levels, bid, ask) of candle k, levels in ticks, lowest first."""
    a = cd["prof_off"][k]
    b = cd["prof_off"][k + 1]
    levels = np.arange(cd["L"][k], cd["H"][k] + 1)
    return levels, cd["prof_bid"][a:b], cd["prof_ask"][a:b]


@njit(cache=True)
def imbalances(bid, ask, ratio, min_vol):
    """Diagonal imbalances on rows of 1 tick (index 0 = lowest). Returns (buy, sell) flags as int8."""
    n = len(bid)
    buy = np.zeros(n, np.int8)
    sell = np.zeros(n, np.int8)
    for i in range(n):
        # sell at i: bid(i) against ask one tick higher
        if bid[i] >= min_vol:
            above = 0.0
            if i + 1 < n:
                above = ask[i + 1]
            if bid[i] >= ratio * above:
                sell[i] = 1
        # buy at i: ask(i) against bid one tick lower
        if ask[i] >= min_vol:
            below = 0.0
            if i - 1 >= 0:
                below = bid[i - 1]
            if ask[i] >= ratio * below:
                buy[i] = 1
    return buy, sell
