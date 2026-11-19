"""
Trade list of ONE config from the candidate outcomes (same rule as f06: one position at a time,
a signal is taken only if its candle closes after the exit of the previous trade, same day).
"""
import numpy as np
import pandas as pd


def trades_for(cand, close_s, pnl, t_exit, members, slot, mode=0):
    rows = []
    last_d = -1
    last_t = -1
    for c in members:
        d = int(cand[c, 0])
        if d != last_d:
            last_d = d
            last_t = -1
        if close_s[c] < last_t:
            continue
        p = float(pnl[c, mode, slot])
        if p != p:
            continue
        rows.append((c, d, int(cand[c, 1]), int(cand[c, 2]), int(close_s[c]), int(t_exit[c, mode, slot]), p))
        last_t = int(t_exit[c, mode, slot])
    return pd.DataFrame(rows, columns=["cand", "d", "k", "side", "close_s", "exit_s", "pnl"])


def max_drawdown(pnl):
    if len(pnl) == 0:
        return 0.0
    eq = np.cumsum(pnl)
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    return float(np.min(eq - peak))


def summary(tr, n_days):
    p = tr["pnl"].values
    row = {"trades": int(len(p)), "days_in_period": int(n_days)}
    if len(p) == 0:
        return row
    row["mean_pts"] = float(p.mean())
    if len(p) > 1:
        row["sd_pts"] = float(p.std(ddof=1))
        row["t"] = float(p.mean() / p.std(ddof=1) * np.sqrt(len(p)))
    row["total_pts"] = float(p.sum())
    row["win_rate"] = float(np.mean(p > 0))
    row["pts_per_day"] = float(p.sum() / n_days)
    row["trades_per_day"] = float(len(p) / n_days)
    row["max_drawdown_pts"] = max_drawdown(p)
    row["mean_usd_1MNQ"] = float(p.mean() * 2.0)
    return row
