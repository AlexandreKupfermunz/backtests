"""Value areas of the PREVIOUS legs, compared with the trade zone of the current leg (round 2)."""
import numpy as np
from numba import njit

from lib.legs import profile, value_area

N_PREV = 3


@njit(cache=True)
def swings(h, l, atr, k_rev):
    """Every zigzag leg, up and down, no size filter. Rows: start bar, end bar, direction."""
    n = len(h)
    res = []
    i0 = 0
    while i0 < n and np.isnan(atr[i0]):
        i0 += 1
    out = np.empty((0, 3), np.int64)
    if i0 >= n:
        return out
    mode = 0
    hi = i0
    lo = i0
    for j in range(i0 + 1, n):
        thr = k_rev * atr[j]
        if mode == 0:
            if h[j] > h[hi]:
                hi = j
            if l[j] < l[lo]:
                lo = j
            if h[hi] - l[j] >= thr and hi < j:
                mode = -1
                lo = j
            elif h[j] - l[lo] >= thr and lo < j:
                mode = 1
                hi = j
        elif mode == 1:
            if h[j] > h[hi]:
                hi = j
            elif h[hi] - l[j] >= thr:
                res.append((lo, hi, 1))
                mode = -1
                lo = j
        else:
            if l[j] < l[lo]:
                lo = j
            elif h[j] - l[lo] >= thr:
                res.append((hi, lo, -1))
                mode = 1
                hi = j
    out = np.empty((len(res), 3), np.int64)
    for q in range(len(res)):
        for x in range(3):
            out[q, x] = res[q][x]
    return out


@njit(cache=True)
def swing_areas(o, h, l, c, bv, av, sw, row, method, share):
    """Low and high price (ticks) of the value area of every swing."""
    out = np.empty((len(sw), 2), np.int64)
    for q in range(len(sw)):
        a = min(sw[q, 0], sw[q, 1])
        b = max(sw[q, 0], sw[q, 1])
        base, bid, ask = profile(o, h, l, c, bv, av, a, b, row, method)
        _, x, y = value_area(bid + ask, share)
        out[q, 0] = base + x * row
        out[q, 1] = base + y * row + row - 1
    return out


def overlap(L, H, i_start, side, sw, va, z_lo, z_hi):
    """
    For one current leg (L, H in the flipped market of its side): the last N_PREV swings that ended at or before
    its start, most recent first. Returns cover (share of the zone covered by the value area) and
    inside (share of the value area that is in the zone), nan when there is no such swing.
    """
    cover = np.full(N_PREV, np.nan)
    inside = np.full(N_PREV, np.nan)
    size = H - L
    p1 = side * (H - z_hi * size)
    p2 = side * (H - z_lo * size)
    zone_lo = min(p1, p2)
    zone_hi = max(p1, p2)
    prev = np.flatnonzero(sw[:, 1] <= i_start)[::-1][:N_PREV]
    for x, q in enumerate(prev):
        common = max(0.0, min(zone_hi, va[q, 1]) - max(zone_lo, va[q, 0]))
        cover[x] = common / (zone_hi - zone_lo)
        inside[x] = common / max(va[q, 1] - va[q, 0], 1)
    return cover, inside
