"""Summary statistics for a list of trades (in R)."""
import numpy as np
import pandas as pd


def longest_losing_streak(r_values):
    best = 0
    current = 0
    for r in r_values:
        if r < 0:
            current += 1
            if current > best:
                best = current
        else:
            current = 0
    return best


def longest_flat_period_days(dates, r_values):
    """Longest calendar time (days) without a new equity high."""
    if len(r_values) == 0:
        return 0
    equity = np.cumsum(r_values)
    peak = 0.0
    peak_date = dates[0]
    longest = 0
    for d, eq in zip(dates, equity):
        if eq > peak:
            peak = eq
            peak_date = d
        else:
            gap = (d - peak_date).days
            if gap > longest:
                longest = gap
    return longest


def summarize(trades, bar_index, point_value):
    """trades: rows of the outcome table that were taken."""
    out = {}
    n = len(trades)
    out["trades"] = int(n)
    if n == 0:
        return out
    r = trades["R"].to_numpy()
    dates = bar_index[trades["entry_bar"].to_numpy()]
    out["total_R"] = float(r.sum())
    out["mean_R"] = float(r.mean())
    if n > 1:
        out["t_stat"] = float(r.mean() / (r.std(ddof=1) / np.sqrt(n)))
    else:
        out["t_stat"] = float("nan")
    wins = r[r > 0].sum()
    losses = -r[r < 0].sum()
    if losses > 0:
        out["profit_factor"] = float(wins / losses)
    else:
        out["profit_factor"] = float("inf")
    out["win_rate"] = float((r > 0).mean())
    out["median_R"] = float(np.median(r))
    equity = np.cumsum(r)
    peak = np.maximum.accumulate(np.concatenate(([0.0], equity)))[1:]
    out["max_dd_R"] = float((peak - equity).max())
    out["longest_losing_streak"] = int(longest_losing_streak(r))
    out["longest_no_new_high_days"] = int(longest_flat_period_days(list(dates), r))
    k = int(np.ceil(0.05 * n))
    out["total_R_without_best_5pct"] = float(np.sort(r)[:-k].sum())
    out["pnl_usd_1_contract"] = float((trades["pnl_pts"] * point_value).sum())
    out["longs"] = int((trades["direction"] == 1).sum())
    out["shorts"] = int((trades["direction"] == -1).sum())
    out["total_R_longs"] = float(r[trades["direction"].to_numpy() == 1].sum())
    out["total_R_shorts"] = float(r[trades["direction"].to_numpy() == -1].sum())
    years = pd.Series(r, index=dates).groupby(dates.year).agg(["count", "sum"])
    out["by_year"] = {int(y): {"trades": int(row["count"]), "R": float(row["sum"])} for y, row in years.iterrows()}
    return out
