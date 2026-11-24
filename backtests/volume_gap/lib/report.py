"""Trade lists of one setting, one position at a time, and their summary."""
import numpy as np
import pandas as pd

DAY_NS = 86_400 * 1_000_000_000


def one_at_a_time(fill_ts, exit_ts, pnl):
    """Keep a trade only if it is filled after the exit of the previous kept trade. Inputs: 1-d arrays."""
    ok = ~np.isnan(pnl)
    idx = np.flatnonzero(ok)
    idx = idx[np.argsort(fill_ts[idx], kind="stable")]
    keep = []
    last_exit = -1
    for i in idx:
        if fill_ts[i] > last_exit:
            keep.append(i)
            last_exit = exit_ts[i]
    return np.array(keep, dtype=np.int64)


def summary(pnl, days=None, point_value=2.0):
    pnl = np.asarray(pnl, float)
    n = len(pnl)
    out = {"trades": n}
    if n == 0:
        return out
    out["mean_pts"] = pnl.mean()
    if n > 1:
        out["t"] = pnl.mean() / (pnl.std(ddof=1) / np.sqrt(n))
    else:
        out["t"] = np.nan
    out["win_rate"] = (pnl > 0).mean()
    out["total_pts"] = pnl.sum()
    eq = np.cumsum(pnl)
    out["max_dd_pts"] = float((eq - np.maximum.accumulate(np.concatenate([[0], eq]))[1:]).min())
    out["total_usd_1_micro"] = pnl.sum() * point_value
    if days is not None and days > 0:
        out["trades_per_day"] = n / days
    return out
