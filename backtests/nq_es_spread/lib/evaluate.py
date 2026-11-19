"""
Summaries of a trade list: mean, t, max drawdown, $ per day, and the DRIFT reference of the pre-registration
(same legs, same direction, same sizes, entry at the same minute of the day, held the same time,
averaged over all days of the same period, same costs).
"""
import numpy as np
import pandas as pd

import sim


def legs_of(typ, leader_nq):
    """(use NQ leg, use ES leg) for a trade type."""
    if typ == 0:
        return True, True
    if typ == 1:
        if leader_nq == 1:
            return False, True
        return True, False
    if leader_nq == 1:
        return True, False
    return False, True


def reference_pnl(mn, trades, typ, period_rows, slip=1.0):
    nq = mn.window("nq")[period_rows]
    es = mn.window("es")[period_rows]
    mean_nq = np.nanmean(nq, axis=0)
    mean_es = np.nanmean(es, axis=0)
    out = np.zeros(len(trades))
    for i, (_, t) in enumerate(trades.iterrows()):
        j0 = int(t["j0"])
        xm = int(min(t["exit_min"], 480))
        s = 1.0
        if t["z"] < 0:
            s = -1.0
        b = float(t["b"])
        use_nq, use_es = legs_of(typ, int(t["leader_nq"]))
        gross = 0.0
        cost = 0.0
        if use_nq:
            gross += -s * sim.NQ_USD_PER_TICK * (mean_nq[xm] - mean_nq[j0])
            cost += sim.A_MNQ * (2.0 * slip * 0.5 + sim.COMM)
        if use_es:
            gross += s * sim.ES_USD_PER_TICK_PER_LOT * b * (mean_es[xm] - mean_es[j0])
            cost += b * (2.0 * slip * 1.25 + sim.COMM)
        out[i] = gross - cost
    return out


def max_drawdown(pnl):
    if len(pnl) == 0:
        return 0.0
    eq = np.cumsum(pnl)
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    return float(np.min(eq - peak))


def summary(trades, n_days, ref=None):
    pnl = trades["pnl"].values
    n = len(pnl)
    row = {"trades": n, "days_in_period": n_days}
    if n == 0:
        return row
    row["mean_usd"] = float(pnl.mean())
    if n > 1:
        sd = float(pnl.std(ddof=1))
        row["sd_usd"] = sd
        row["t"] = float(pnl.mean() / sd * np.sqrt(n))
    row["total_usd"] = float(pnl.sum())
    row["win_rate"] = float(np.mean(pnl > 0))
    row["usd_per_day"] = float(pnl.sum() / n_days)
    row["trades_per_day"] = float(n / n_days)
    row["max_drawdown_usd"] = max_drawdown(pnl)
    by_day = trades.groupby("d")["pnl"].sum()
    row["worst_day_usd"] = float(by_day.min())
    row["best_day_usd"] = float(by_day.max())
    if ref is not None:
        row["reference_mean_usd"] = float(np.mean(ref))
        row["beats_reference"] = bool(pnl.mean() > np.mean(ref))
    return row


def verdict(row, official):
    """Pre-registered verdict. Selections for information can at best be A_SURVEILLER."""
    mean = row.get("mean_usd", np.nan)
    t = row.get("t", np.nan)
    beats = row.get("beats_reference", False)
    if not (mean > 0):
        return "REJETE"
    if official and t > 2 and beats:
        return "CONFIRME"
    if t >= 1:
        return "A_SURVEILLER"
    return "REJETE"
