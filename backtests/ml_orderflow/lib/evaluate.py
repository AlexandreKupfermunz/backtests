"""
Trading the predictions: one position at a time, P&L per day, chance test, BH, Deflated Sharpe.

Chance test (frozen): a coin per day flips the side of every trade of that day. The P&L of a flipped
trade is the opposite-side label of the same event and exit (same schedule kept).
"""
import math

import numpy as np
from numba import njit

import common as C


@njit(cache=True)
def schedule(take, day_pos, t0, exit_ds, g_real, g_opp, n_days):
    """
    take: bool per event (signal on), events sorted by time.
    Returns per-day sums of the real and opposite gross ticks, and number of trades per day.
    An event is skipped while the previous trade of the same day is still open.
    """
    R = np.zeros(n_days)
    O = np.zeros(n_days)
    N = np.zeros(n_days, dtype=np.int64)
    busy_until = -1
    cur_day = -1
    for e in range(len(take)):
        d = day_pos[e]
        if d != cur_day:
            cur_day = d
            busy_until = -1
        if not take[e]:
            continue
        if t0[e] < busy_until:
            continue
        R[d] += g_real[e]
        O[d] += g_opp[e]
        N[d] += 1
        busy_until = t0[e] + exit_ds[e] * 100_000_000
    return R, O, N


def t_stat(x):
    n = len(x)
    sd = x.std(ddof=1)
    if sd == 0 or n < 2:
        return 0.0
    return float(x.mean() / sd * math.sqrt(n))


def t_of_draws(R, O, flips):
    """R, O: per-day $; flips: (draws, days) bool. Returns t for every draw."""
    S = np.where(flips, O[None, :], R[None, :])
    m = S.mean(axis=1)
    sd = S.std(axis=1, ddof=1)
    sd[sd == 0] = np.inf
    return m / sd * math.sqrt(S.shape[1])


def bh(pvals, q=0.10):
    p = np.asarray(pvals, dtype=float)
    n = len(p)
    order = np.argsort(p)
    passed = np.zeros(n, dtype=bool)
    k_max = -1
    for rank, i in enumerate(order, start=1):
        if p[i] <= q * rank / n:
            k_max = rank
    if k_max > 0:
        passed[order[:k_max]] = True
    adj = np.minimum.accumulate((p[order] * n / np.arange(1, n + 1))[::-1])[::-1]
    p_adj = np.empty(n)
    p_adj[order] = np.minimum(adj, 1.0)
    return passed, p_adj


def deflated_sharpe(daily, all_srs):
    """Bailey & Lopez de Prado. daily = per-day P&L of the best setting, all_srs = daily SR of every setting tried."""
    from scipy.stats import norm, skew, kurtosis
    T = len(daily)
    sr = daily.mean() / daily.std(ddof=1)
    N = len(all_srs)
    var_sr = np.var(all_srs, ddof=1)
    emc = 0.5772156649
    if N > 1:
        sr0 = math.sqrt(var_sr) * ((1 - emc) * norm.ppf(1 - 1.0 / N) + emc * norm.ppf(1 - 1.0 / (N * math.e)))
    else:
        sr0 = 0.0
    g3 = skew(daily)
    g4 = kurtosis(daily, fisher=False)
    denom = math.sqrt(max(1e-12, 1 - g3 * sr + (g4 - 1) / 4.0 * sr * sr))
    return float(norm.cdf((sr - sr0) * math.sqrt(T - 1) / denom)), float(sr), float(sr0)
