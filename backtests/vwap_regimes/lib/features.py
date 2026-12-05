"""Features and labels for the VWAP buyer / seller test.

Decision time T = 08:00 + m minutes, m = 120 (10:00) ... 464 (15:44).
Features only use seconds < T (minutes m-w ... m-1).
Entry: close of second T. Path: seconds T+1 ... T+900.
"""
import numpy as np
from numba import njit

WINDOWS = [1, 5, 15, 60]
M_FIRST = 120
M_LAST = 464
HORIZON_S = 900
KS = [0.5, 0.75, 1.0, 1.25]

def minute_aggregates(h, l, c, av, bv):
    """One row per minute (480 minutes) for one day."""
    n_min = len(c) // 60
    hh = h.reshape(n_min, 60)
    ll = l.reshape(n_min, 60)
    cc = c.reshape(n_min, 60)
    aa = av.reshape(n_min, 60).astype(np.float64)
    bb = bv.reshape(n_min, 60).astype(np.float64)
    tp = (hh.astype(np.float64) + ll + cc) / 3.0
    out = {
        "mh": hh.max(axis=1),
        "ml": ll.min(axis=1),
        "mc": cc[:, -1].astype(np.float64),
        "ma": aa.sum(axis=1),
        "mb": bb.sum(axis=1),
        "mpa": (aa * tp).sum(axis=1),
        "mpb": (bb * tp).sum(axis=1),
    }
    return out


def cumsum0(x):
    return np.concatenate(([0.0], np.cumsum(x)))


def window_range(mh, ml, starts, ends):
    """high - low over the minutes [start, end) for each decision."""
    out = np.empty(len(starts))
    for i in range(len(starts)):
        a = starts[i]
        b = ends[i]
        out[i] = mh[a:b].max() - ml[a:b].min()
    return out


def day_features(h, l, c, av, bv):
    agg = minute_aggregates(h, l, c, av, bv)
    mh = agg["mh"]
    ml = agg["ml"]
    mc = agg["mc"]
    ca = cumsum0(agg["ma"])
    cb = cumsum0(agg["mb"])
    cpa = cumsum0(agg["mpa"])
    cpb = cumsum0(agg["mpb"])

    m = np.arange(M_FIRST, M_LAST + 1)
    f = {}

    # ATR: mean of the ranges of the 8 previous 15-minute blocks
    atr = np.zeros(len(m))
    for j in range(8):
        atr += window_range(mh, ml, m - 15 * (j + 1), m - 15 * j)
    atr = atr / 8.0
    atr = np.maximum(atr, 4.0)  # at least 1 point
    f["atr"] = atr

    close = mc[m - 1]
    f["close"] = close

    # ----- M0 : baseline -----
    for w in WINDOWS:
        f["ret_%d" % w] = (close - mc[m - w - 1]) / atr
        A = ca[m] - ca[m - w]
        B = cb[m] - cb[m - w]
        tot = A + B
        cvd = np.zeros(len(m))
        pos = tot > 0
        cvd[pos] = (A[pos] - B[pos]) / tot[pos]
        f["cvd_%d" % w] = cvd
    f["rng15_atr"] = window_range(mh, ml, m - 15, m) / atr
    vol5 = (ca[m] + cb[m]) - (ca[m - 5] + cb[m - 5])
    vol60 = (ca[m] + cb[m]) - (ca[m - 60] + cb[m - 60])
    vr = np.ones(len(m))
    pos = vol60 > 0
    vr[pos] = vol5[pos] / (vol60[pos] / 12.0)
    f["vol_ratio"] = vr
    f["atr_price"] = atr / close
    f["tod"] = (m - 90).astype(np.float64)
    day_hi = np.array([mh[90:k].max() for k in m])
    day_lo = np.array([ml[90:k].min() for k in m])
    rng = day_hi - day_lo
    pd_ = np.full(len(m), 0.5)
    pos = rng > 0
    pd_[pos] = (close[pos] - day_lo[pos]) / rng[pos]
    f["pos_day"] = pd_

    # ----- M1, M2, M3a -----
    dn = {}
    for w in WINDOWS:
        scale = atr * np.sqrt(w / 15.0)
        for tag, a0, a1 in (("", m - w, m), ("prev", m - 2 * w, m - w)):
            A = ca[a1] - ca[a0]
            B = cb[a1] - cb[a0]
            PA = cpa[a1] - cpa[a0]
            PB = cpb[a1] - cpb[a0]
            tot = A + B
            vwap = np.where(tot > 0, (PA + PB) / np.maximum(tot, 1e-12), close)
            both = (A > 0) & (B > 0)
            delta = np.zeros(len(m))
            delta[both] = PA[both] / A[both] - PB[both] / B[both]
            rngw = window_range(mh, ml, a0, a1)
            delta_norm = delta / np.maximum(rngw, 0.1 * scale)
            if tag == "":
                f["vwapdist_%d" % w] = (close - vwap) / atr
                f["dnorm_%d" % w] = delta_norm
                f["datr_%d" % w] = delta / scale
                dn[w] = delta_norm
            else:
                f["dnorm_prev_%d" % w] = delta_norm
    for w in WINDOWS:
        f["dd_time_%d" % w] = dn[w] - f["dnorm_prev_%d" % w]

    # ----- M3b : entre horizons -----
    f["dd_h_1_5"] = dn[1] - dn[5]
    f["dd_h_5_15"] = dn[5] - dn[15]
    f["dd_h_15_60"] = dn[15] - dn[60]
    f["dd_h_1_60"] = dn[1] - dn[60]

    return m, f


@njit(cache=True)
def first_touch(h, l, p0, k_ticks, t0, horizon):
    """Returns 2 (upper barrier first), 0 (lower first),
    1 (none), -1 (both in the same second), and the second of the touch."""
    up = p0 + k_ticks
    dn = p0 - k_ticks
    for s in range(t0 + 1, t0 + horizon + 1):
        hit_up = h[s] >= up
        hit_dn = l[s] <= dn
        if hit_up and hit_dn:
            return -1, s - t0
        if hit_up:
            return 2, s - t0
        if hit_dn:
            return 0, s - t0
    return 1, horizon


def day_labels(h, l, c, m, atr):
    t0s = m * 60  # seconde T
    p0 = c[t0s].astype(np.float64)
    pend = c[t0s + HORIZON_S].astype(np.float64)
    out = {"p0": p0, "R": (pend - p0) / atr, "pend": pend}
    for k in KS:
        lab = np.empty(len(m), dtype=np.int8)
        tt = np.empty(len(m), dtype=np.int16)
        for i in range(len(m)):
            a, b = first_touch(h, l, p0[i], k * atr[i], t0s[i], HORIZON_S)
            lab[i] = a
            tt[i] = b
        out["lab_%s" % k] = lab
        out["tt_%s" % k] = tt
    return out


def feature_groups(all_cols):
    g0 = []
    for w in WINDOWS:
        g0.append("ret_%d" % w)
        g0.append("cvd_%d" % w)
    g0 += ["rng15_atr", "vol_ratio", "atr_price", "tod", "pos_day"]
    g1 = ["vwapdist_%d" % w for w in WINDOWS]
    g2 = []
    for w in WINDOWS:
        g2.append("dnorm_%d" % w)
        g2.append("datr_%d" % w)
    g3a = []
    for w in WINDOWS:
        g3a.append("dnorm_prev_%d" % w)
        g3a.append("dd_time_%d" % w)
    g3b = ["dd_h_1_5", "dd_h_5_15", "dd_h_15_60", "dd_h_1_60"]
    sets = {
        "M0": g0,
        "M1": g0 + g1,
        "M2": g0 + g1 + g2,
        "M3a": g0 + g1 + g2 + g3a,
        "M3b": g0 + g1 + g2 + g3b,
        "M3": g0 + g1 + g2 + g3a + g3b,
    }
    for name in sets:
        for col in sets[name]:
            assert col in all_cols, col
    return sets
