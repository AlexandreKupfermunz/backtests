"""
Statistics of the box_us_open study: t per config, null test (mirror coin per day), smoothing, blocks, DSR.
"""
import math

import numpy as np
from numba import njit, prange
from scipy.stats import norm


@njit(cache=True)
def t_of(x, m):
    n = 0
    s = 0.0
    s2 = 0.0
    for i in range(x.shape[0]):
        if m[i]:
            n += 1
            s += x[i]
            s2 += x[i] * x[i]
    if n < 2:
        return 0.0, n, 0.0
    mean = s / n
    var = (s2 - n * mean * mean) / (n - 1)
    if var <= 0:
        return 0.0, n, mean
    return mean / math.sqrt(var) * math.sqrt(n), n, mean


@njit(parallel=True, cache=True)
def all_t(R, MASK, min_n):
    n_cfg = R.shape[0]
    t = np.zeros(n_cfg)
    n = np.zeros(n_cfg, dtype=np.int64)
    mean = np.zeros(n_cfg)
    for k in prange(n_cfg):
        a, b, c = t_of(R[k], MASK[k])
        n[k] = b
        mean[k] = c
        if b >= min_n:
            t[k] = a
        else:
            t[k] = np.nan
    return t, n, mean


@njit(parallel=True, cache=True)
def null_counts(R, M, MASK, coins, min_n, thr):
    """coins[run, day] = True -> the mirror replaces the real trade that day. Returns count of t > thr per run."""
    n_run = coins.shape[0]
    n_cfg = R.shape[0]
    n_day = R.shape[1]
    out = np.zeros(n_run, dtype=np.int64)
    best = np.zeros(n_run)
    for r in prange(n_run):
        cnt = 0
        bt = -1e9
        for k in range(n_cfg):
            n = 0
            s = 0.0
            s2 = 0.0
            for d in range(n_day):
                if MASK[k, d]:
                    v = R[k, d]
                    if coins[r, d]:
                        v = M[k, d]
                    n += 1
                    s += v
                    s2 += v * v
            if n >= min_n:
                mean = s / n
                var = (s2 - n * mean * mean) / (n - 1)
                if var > 0:
                    tt = mean / math.sqrt(var) * math.sqrt(n)
                    if tt > thr:
                        cnt += 1
                    if tt > bt:
                        bt = tt
        out[r] = cnt
        best[r] = bt
    return out, best


def bh(pvals):
    p = np.asarray(pvals, dtype=float)
    n = len(p)
    order = np.argsort(p)
    adj = np.empty(n)
    prev = 1.0
    for rank in range(n - 1, -1, -1):
        i = order[rank]
        v = p[i] * n / (rank + 1)
        if v < prev:
            prev = v
        adj[i] = prev
    return adj


def deflated_sharpe(x, n_trials, var_sr):
    """x: daily pnl of the chosen config. SR per day. Bailey and Lopez de Prado (2014)."""
    x = np.asarray(x, dtype=float)
    T = len(x)
    if T < 3 or x.std(ddof=1) == 0:
        return float("nan")
    sr = x.mean() / x.std(ddof=1)
    z = (x - x.mean()) / x.std(ddof=0)
    skew = float(np.mean(z ** 3))
    kurt = float(np.mean(z ** 4))
    g = 0.5772156649
    if n_trials < 2:
        sr0 = 0.0
    else:
        sr0 = math.sqrt(var_sr) * ((1 - g) * norm.ppf(1 - 1.0 / n_trials) + g * norm.ppf(1 - 1.0 / (n_trials * math.e)))
    den = 1 - skew * sr + (kurt - 1) / 4.0 * sr * sr
    if den <= 0:
        return float("nan")
    return float(norm.cdf((sr - sr0) * math.sqrt(T - 1) / math.sqrt(den)))
