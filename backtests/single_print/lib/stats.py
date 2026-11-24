"""Petites fonctions de statistiques."""
import numpy as np
import pandas as pd


def daily_t(net, session):
    """t-stat on the sum per day (trades of the same day are not independent)."""
    df = pd.DataFrame({"net": net, "s": session}).dropna()
    if len(df) == 0:
        return np.nan, 0
    day = df.groupby("s")["net"].sum()
    n = len(day)
    if n < 3:
        return np.nan, n
    sd = day.std(ddof=1)
    if sd <= 0:
        return np.nan, n
    return float(day.mean() / sd * np.sqrt(n)), n


def summary(net, session):
    """n, net mean per trade, % winners, daily t."""
    net = np.asarray(net, dtype=float)
    ok = np.isfinite(net)
    n = int(ok.sum())
    if n == 0:
        return {"n": 0, "mean": np.nan, "win": np.nan, "t": np.nan, "days": 0}
    t, days = daily_t(net[ok], np.asarray(session)[ok])
    return {
        "n": n,
        "mean": float(net[ok].mean()),
        "win": float((net[ok] > 0).mean()),
        "t": t,
        "days": days,
    }


def blocks_positive(net, s_idx, n_blocks=4):
    """Number of time blocks (out of n_blocks) where the mean is positive."""
    net = np.asarray(net, dtype=float)
    s_idx = np.asarray(s_idx)
    ok = np.isfinite(net)
    if ok.sum() == 0:
        return 0
    net = net[ok]
    s_idx = s_idx[ok]
    edges = np.quantile(s_idx, np.linspace(0, 1, n_blocks + 1))
    count = 0
    for b in range(n_blocks):
        if b == n_blocks - 1:
            m = (s_idx >= edges[b]) & (s_idx <= edges[b + 1])
        else:
            m = (s_idx >= edges[b]) & (s_idx < edges[b + 1])
        if m.sum() > 0 and net[m].mean() > 0:
            count += 1
    return count
