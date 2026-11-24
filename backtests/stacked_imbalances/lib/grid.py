"""
Grid of settings and aggregation by day (sums, squares, counts), real and mirror.

Inside one group (market, t, x) a setting = k x invalidation mode x expiry x entry level x volatility filter x exit.
"""
import os

import numpy as np
import scipy.sparse as sp

import config
from lib import engine as E

MIN_NS = 60 * 1_000_000_000
VOL_FILTERS = ["none", "appr_q50", "appr_q33", "atr_q50", "atr_q33"]
NK = len(config.STACK_MIN)
NM = len(E.MODES)
NX = len(config.EXPIRIES)
NL = len(E.LEVELS)
NV = len(VOL_FILTERS)
NE = len(E.EXITS)
SHAPE = (NK, NM, NX, NL, NV, NE)


def day_number(s):
    return int(np.datetime64(s, "D").astype(np.int64))


def period_of_days(days):
    out = np.full(len(days), -1, np.int8)
    for code, (a, b) in enumerate([config.DISCOVERY, config.VALIDATION, config.HOLDOUT]):
        out[(days >= day_number(a)) & (days <= day_number(b))] = code
    return out


def load(mkt, t, x):
    return dict(np.load(os.path.join(config.WORK, "out_%s_t%d_x%d.npz" % (mkt, t, int(x * 100)))))


def vol_thresholds(mkt):
    """33rd and 50th percentiles of the two volatility measures over all DISCOVERY fills of the market."""
    ap = []
    at = []
    for t in config.TIMEFRAMES:
        for x in config.RATIOS:
            z = load(mkt, t, x)
            disc = period_of_days(z["day"]) == 0
            f = z["fill_ts"][disc] > 0
            ap.append(z["approach"][disc][f])
            at.append(z["atr_ratio"][disc][f])
    ap = np.concatenate(ap)
    at = np.concatenate(at)
    at = at[np.isfinite(at)]
    return {"appr_q33": float(np.percentile(ap, 33)), "appr_q50": float(np.percentile(ap, 50)),
            "atr_q33": float(np.percentile(at, 33)), "atr_q50": float(np.percentile(at, 50))}


def membership(z, sel, thr):
    """Boolean (stacks, NK, NM, NX, NL, NV): is the filled trade of this level part of the setting?"""
    length = z["length"][sel]
    fill = z["fill_ts"][sel]
    form = z["form_ts"][sel]
    valid = z["valid"][sel]
    appr = z["approach"][sel]
    atr = z["atr_ratio"][sel]
    ns = len(length)
    out = np.zeros((ns, NK, NM, NX, NL, NV), bool)
    kk = np.stack([length >= k for k in config.STACK_MIN], 1)                     # (ns, NK)
    xx = np.stack([(fill > 0) & (fill - form[:, None] <= m * MIN_NS) for m in config.EXPIRIES], 2)  # (ns, NL, NX)
    vv = np.ones((ns, NL, NV), bool)
    vv[:, :, 1] = appr <= thr["appr_q50"]
    vv[:, :, 2] = appr <= thr["appr_q33"]
    with np.errstate(invalid="ignore"):
        vv[:, :, 3] = atr <= thr["atr_q50"]
        vv[:, :, 4] = atr <= thr["atr_q33"]
    # valid: (ns, NL, NM)
    out = (kk[:, :, None, None, None, None]
           & valid.transpose(0, 2, 1)[:, None, :, None, :, None]
           & xx.transpose(0, 2, 1)[:, None, None, :, :, None]
           & vv[:, None, None, None, :, :])
    return out


def day_sums(z, sel, thr, days, chunk=4000):
    """Per day: count, sum, sum of squares (real) and sum, squares (mirror). Each (n_days, n_settings)."""
    idx_all = np.flatnonzero(sel)
    dpos_all = np.searchsorted(days, z["day"][idx_all])
    nset = int(np.prod(SHAPE))
    cnt = np.zeros((len(days), nset))
    s = np.zeros((len(days), nset))
    q = np.zeros((len(days), nset))
    ms = np.zeros((len(days), nset))
    mq = np.zeros((len(days), nset))
    for a in range(0, len(idx_all), chunk):
        idx = idx_all[a:a + chunk]
        sub = np.zeros(len(z["day"]), bool)
        sub[idx] = True
        mem = membership(z, sub, thr).astype(np.float32)                   # (n, NK, NM, NX, NL, NV)
        p = np.nan_to_num(z["pnl"][idx]).astype(np.float32)               # (n, NL, NE)
        m = np.nan_to_num(z["mir"][idx]).astype(np.float32)
        full = mem[..., None]                                              # (n, NK, NM, NX, NL, NV, 1)
        pp = p[:, None, None, None, :, None, :]
        mm = m[:, None, None, None, :, None, :]
        n = len(idx)
        D = sp.csr_matrix((np.ones(n), (dpos_all[a:a + chunk], np.arange(n))), shape=(len(days), n))
        F = np.broadcast_to(full, (n,) + SHAPE).reshape(n, -1)
        cnt += D @ F
        X = (full * pp).reshape(n, -1)
        s += D @ X
        q += D @ (X * X)
        Y = (full * mm).reshape(n, -1)
        ms += D @ Y
        mq += D @ (Y * Y)
    return cnt, s, q, ms, mq


def tstat(cnt, s, q):
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = s / cnt
        var = (q - cnt * mean * mean) / (cnt - 1)
        t = mean / np.sqrt(np.maximum(var, 0) / cnt)
    return mean, t
