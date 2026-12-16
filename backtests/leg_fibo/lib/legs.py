"""
Legs, profiles of the leg, and the reaction in the zone. EVERYTHING HERE IS WRITTEN FOR LONGS:
for shorts the market is flipped first (lib.bars.flip).

Leg      : bar by bar zigzag. A leg goes from a low L to a high H. It is confirmed when price comes back
           k x ATR from H (ATR of 14 closed candles of t minutes). Kept if H - L >= k x ATR / 0.62, so the
           leg is always confirmed before price reaches the zone.
Retrace  : r(p) = (H - p) / (H - L).  r = 0 at the high, r = 1 at the low.
Profile  : only the bars between the bar of L and the bar of H.
"""
import numpy as np
from numba import njit

MIN_NS = 60 * 1_000_000_000

F = ["L", "H", "iL", "iH", "iconf", "atr", "poc", "val", "vah", "dzone", "dpoc", "tpoc", "tmin_zone", "dleg",
     "vzone", "itouch", "ireact", "react_lo", "react_delta", "react_vol", "react_stack", "near_poc", "near_mid",
     "react_close", "react_ts"]
NF = len(F)


@njit(cache=True)
def candles(ts, o, h, l, c, bv, av, t_ns):
    """Clock candles of one day. Returns end time, OHLC, volume, delta, first and last+1 bar."""
    n = len(ts)
    start = np.empty(n, np.int64)
    m = 0
    for i in range(n):
        if i == 0 or ts[i] // t_ns != ts[i - 1] // t_ns:
            start[m] = i
            m += 1
    out = np.empty((m, 9), np.int64)
    for k in range(m):
        a = start[k]
        b = n
        if k + 1 < m:
            b = start[k + 1]
        hi = h[a]
        lo = l[a]
        v = 0
        d = 0
        for j in range(a, b):
            if h[j] > hi:
                hi = h[j]
            if l[j] < lo:
                lo = l[j]
            v += bv[j] + av[j]
            d += av[j] - bv[j]
        out[k, 0] = (ts[a] // t_ns + 1) * t_ns
        out[k, 1] = o[a]
        out[k, 2] = hi
        out[k, 3] = lo
        out[k, 4] = c[b - 1]
        out[k, 5] = v
        out[k, 6] = d
        out[k, 7] = a
        out[k, 8] = b
    return out


@njit(cache=True)
def atr_per_bar(ts, cd, length):
    """Mean true range of the last `length` CLOSED candles, for every bar (nan before)."""
    m = len(cd)
    tr = np.empty(m)
    for k in range(m):
        tr[k] = cd[k, 2] - cd[k, 3]
        if k > 0:
            tr[k] = max(tr[k], abs(cd[k, 2] - cd[k - 1, 4]), abs(cd[k, 3] - cd[k - 1, 4]))
    out = np.full(len(ts), np.nan)
    for k in range(length, m):
        s = 0.0
        for q in range(k - length, k):
            s += tr[q]
        for j in range(cd[k, 7], cd[k, 8]):
            out[j] = s / length
    return out


@njit(cache=True)
def up_legs(h, l, atr, k_rev):
    """Rows: iL, iH, iconf of the confirmed up legs that are large enough."""
    n = len(h)
    res = []
    i0 = 0
    while i0 < n and np.isnan(atr[i0]):
        i0 += 1
    if i0 >= n:
        return np.empty((0, 3), np.int64)
    direction = 0
    ihi = i0
    ilo = i0
    for j in range(i0 + 1, n):
        thr = k_rev * atr[j]
        if direction == 0:
            if h[j] > h[ihi]:
                ihi = j
            if l[j] < l[ilo]:
                ilo = j
            if h[ihi] - l[j] >= thr and ihi < j:
                direction = -1
                ilo = j
            elif h[j] - l[ilo] >= thr and ilo < j:
                direction = 1
                ihi = j
        elif direction == 1:
            if h[j] > h[ihi]:
                ihi = j
            elif h[ihi] - l[j] >= thr:
                if h[ihi] - l[ilo] >= thr / 0.62:
                    res.append((ilo, ihi, j))
                direction = -1
                ilo = j
        else:
            if l[j] < l[ilo]:
                ilo = j
            elif h[j] - l[ilo] >= thr:
                direction = 1
                ihi = j
    out = np.empty((len(res), 3), np.int64)
    for q in range(len(res)):
        out[q, 0] = res[q][0]
        out[q, 1] = res[q][1]
        out[q, 2] = res[q][2]
    return out


@njit(cache=True)
def add_bar(method, o, h, l, c, bv, av, base, row, bid, ask):
    """Spread the volume of a bar on rows (same methods as nq_footprint / volume_gap)."""
    n = h - l + 1
    if method == 3:
        bid[(l - base) // row] += bv
        ask[(h - base) // row] += av
        return
    simple = False
    if o < l or o > h or (c != h and c != l):
        simple = True
    if simple:
        for p in range(l, h + 1):
            bid[(p - base) // row] += bv / n
            ask[(p - base) // row] += av / n
        return
    if c == l and c != h:
        total = (h - o + 1) + (h - l)
        for p in range(l, h + 1):
            w = 0.0
            if p >= o:
                w += 1.0
            if p < h:
                w += 1.0
            bid[(p - base) // row] += bv * w / total
            ask[(p - base) // row] += av * w / total
    else:
        total = (o - l + 1) + (h - l)
        for p in range(l, h + 1):
            w = 0.0
            if p <= o:
                w += 1.0
            if p > l:
                w += 1.0
            bid[(p - base) // row] += bv * w / total
            ask[(p - base) // row] += av * w / total


@njit(cache=True)
def profile(o, h, l, c, bv, av, a, b, row, method):
    """Profile of bars a..b (b included). base = price of the bottom of row 0."""
    lo = l[a]
    hi = h[a]
    for j in range(a, b + 1):
        if l[j] < lo:
            lo = l[j]
        if h[j] > hi:
            hi = h[j]
    base = (lo // row) * row
    nr = (hi - base) // row + 1
    bid = np.zeros(nr)
    ask = np.zeros(nr)
    for j in range(a, b + 1):
        add_bar(method, o[j], h[j], l[j], c[j], float(bv[j]), float(av[j]), base, row, bid, ask)
    return base, bid, ask


@njit(cache=True)
def value_area(vol, share):
    """POC row and the value area [lo, hi], grown one row at a time on the heavier side."""
    nr = len(vol)
    poc = 0
    for i in range(nr):
        if vol[i] > vol[poc]:
            poc = i
    lo = poc
    hi = poc
    acc = vol[poc]
    total = vol.sum()
    while acc < share * total:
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
    return poc, lo, hi


@njit(cache=True)
def stacked_buy(bid, ask, ratio, min_vol):
    """Longest run of diagonal buy imbalances: ask(i) >= ratio x bid(i - 1)."""
    best = 0
    run = 0
    for i in range(1, len(bid)):
        if ask[i] >= min_vol and ask[i] >= ratio * bid[i - 1]:
            run += 1
            if run > best:
                best = run
        else:
            run = 0
    return best


@njit(cache=True)
def events(ts, o, h, l, c, bv, av, cd, atr, legs, row, method, t_ns, z_lo, z_hi, z_mid, invalid, share, imb_ratio,
           imb_min, wait_ns, n_react, t_first, t_last):
    """One row per leg (columns F)."""
    n = len(ts)
    m = len(cd)
    out = np.full((len(legs), NF), np.nan)
    for q in range(len(legs)):
        iL, iH, ic = legs[q]
        if ts[ic] < t_first or ts[ic] >= t_last:
            continue
        L = l[iL]
        H = h[iH]
        S = float(H - L)
        out[q, 0] = L
        out[q, 1] = H
        out[q, 2] = iL
        out[q, 3] = iH
        out[q, 4] = ic
        out[q, 5] = atr[ic]
        # ---- profiles of the leg
        base, bid, ask = profile(o, h, l, c, bv, av, iL, iH, row, method)
        vol = bid + ask
        nr = len(vol)
        poc, va, vb = value_area(vol, share)
        half = (row - 1) / 2.0
        out[q, 6] = (H - (base + poc * row + half)) / S
        out[q, 7] = (H - (base + va * row)) / S
        out[q, 8] = (H - (base + vb * row + row - 1)) / S
        # TPO: number of clock candles of the leg that trade in each row
        tpo = np.zeros(nr)
        j = iL
        while j <= iH:
            key = ts[j] // t_ns
            lo = l[j]
            hi = h[j]
            while j <= iH and ts[j] // t_ns == key:
                if l[j] < lo:
                    lo = l[j]
                if h[j] > hi:
                    hi = h[j]
                j += 1
            for r in range((lo - base) // row, (hi - base) // row + 1):
                tpo[r] += 1
        dz = 0.0
        vz = 0.0
        tmin = 1e9
        bd = 0
        # TPO POC: the row with the most letters, ties -> closest to the middle of the leg
        tp = 0
        for r in range(nr):
            rr = (H - (base + r * row + half)) / S
            d = ask[r] - bid[r]
            if rr >= z_lo and rr <= z_hi:
                dz += d
                vz += vol[r]
                if tpo[r] < tmin:
                    tmin = tpo[r]
            if d > ask[bd] - bid[bd]:
                bd = r
            if tpo[r] > tpo[tp] or (tpo[r] == tpo[tp] and abs(r - nr / 2.0) < abs(tp - nr / 2.0)):
                tp = r
        out[q, 9] = dz / max(vz, 1.0)
        out[q, 10] = (H - (base + bd * row + half)) / S
        out[q, 11] = (H - (base + tp * row + half)) / S
        out[q, 12] = tmin
        out[q, 13] = (ask.sum() - bid.sum()) / max(vol.sum(), 1.0)
        out[q, 14] = vz / max(vol.sum(), 1.0)
        # ---- touch of the zone (62 %)
        p62 = H - z_lo * S
        p79 = H - z_hi * S
        p886 = H - invalid * S
        pmid = H - z_mid * S
        ppoc = H - out[q, 6] * S
        it = -1
        j = ic
        while j < n and ts[j] < ts[ic] + wait_ns and ts[j] < t_last:
            if h[j] > H:
                break
            if l[j] <= p62:
                it = j
                break
            j += 1
        if it < 0:
            continue
        out[q, 15] = it
        # ---- reaction: a closed candle whose low is in the zone and that closes up, in its upper half
        k = 0
        while k < m and cd[k, 8] <= it:
            k += 1
        low = l[it]
        for step in range(n_react):
            if k + step >= m:
                break
            x = k + step
            if cd[x, 0] >= t_last:
                break
            a = cd[x, 7]
            b = cd[x, 8]
            dead = False
            for j in range(max(a, it), b):
                if l[j] < p886 or h[j] > H:
                    dead = True
                    break
            if dead or cd[x, 4] < p79:
                break
            C = cd[x, 4]
            clow = cd[x, 3]
            chigh = cd[x, 2]
            if clow <= p62 and C > cd[x, 1] and C - clow >= 0.5 * (chigh - clow) and C <= H - 0.5 * S:
                base2, b2, a2 = profile(o, h, l, c, bv, av, a, b - 1, row, method)
                mv = 0.0
                cnt = 0
                for y in range(max(0, x - 20), x):
                    mv += cd[y, 5]
                    cnt += 1
                out[q, 16] = b           # first bar after the close of the candle
                out[q, 17] = clow
                out[q, 18] = cd[x, 6] / max(cd[x, 5], 1)
                out[q, 19] = cd[x, 5] / max(mv / max(cnt, 1), 1.0)
                out[q, 20] = stacked_buy(b2, a2, imb_ratio, imb_min)
                tol = 0.03 * S
                out[q, 21] = 0.0
                if clow - tol <= ppoc and ppoc <= chigh + tol:
                    out[q, 21] = 1.0
                out[q, 22] = 0.0
                if clow - tol <= pmid:
                    out[q, 22] = 1.0
                out[q, 23] = C
                out[q, 24] = cd[x, 0]
                break
    return out
