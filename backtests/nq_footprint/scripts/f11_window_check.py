"""
Step f11 (added after the study, information only): does the base signal work better between 11:00 and 14:00 ?
Claim from a trader who uses the strategy. Not pre-registered: no verdict, the hold-out stays closed.

Base signal = Alexandre's definition: rows of 1 tick, value area 70 %, POC in the wick, VA top under the middle
(family A_geometrie, no width limit). For each window, side and period, the 174 exits are run (one position at a time)
and compared with the REFERENCE: same side, same exit, entry at every candle of the same window.

Output: results/window_check.csv (one line per period x side x window x exit) and a summary printed on screen.
"""
import os

import numpy as np
import pandas as pd
from numba import njit

import _paths
import fp_signals as sg
from f05_outcomes import load_candles
from f06_grid import exit_ids as make_exit_ids

WINDOW_ORDER = ["pre", "open", "midday", "afternoon"]


@njit(cache=True)
def seq_stats(day, close_s, pnl, t_exit, members):
    """Same rule as fp_trades.trades_for: a signal is taken only if its candle closes after the previous exit (same day).
    Returns number of trades, sum, sum of squares, number of wins."""
    n = 0
    s = 0.0
    ss = 0.0
    wins = 0
    last_d = -1
    last_t = -1
    for i in range(members.shape[0]):
        c = members[i]
        d = day[c]
        if d != last_d:
            last_d = d
            last_t = -1
        if close_s[c] < last_t:
            continue
        p = pnl[c]
        if p != p:
            continue
        n += 1
        s += p
        ss += p * p
        if p > 0:
            wins += 1
        last_t = t_exit[c]
    return n, s, ss, wins


def load_outcomes(tag):
    z = np.load(os.path.join(_paths.WORK, "outcomes_%s.npz" % tag))
    return {k: z[k] for k in z.files}


def stats_row(n, s, ss):
    if n < 2:
        return np.nan, np.nan
    mean = s / n
    var = (ss - n * mean * mean) / (n - 1)
    if var <= 0:
        return mean, np.nan
    return mean, mean / np.sqrt(var) * np.sqrt(n)


def main():
    cd = load_candles()
    table = pd.read_csv(os.path.join(_paths.OUT, "signal_configs.csv"), index_col="sig")
    slots = pd.read_csv(os.path.join(_paths.OUT, "exit_slots.csv"), index_col="slot")
    ex_ids, slot_r = make_exit_ids(slots)
    base = table[(table["family"] == "A_geometrie") & (table["r_ticks"] == 1) & (table["va_pct"] == 70)
                 & (table["pos"] == "mid") & np.isinf(table["va_width_atr"].astype(float))]
    rows = []
    for period, tag in [("discovery", "disc"), ("validation", "val")]:
        oc = load_outcomes(tag)
        oc_all = load_outcomes(tag + "_all")
        cf = sg.CandFeatures(cd, oc["cand"])
        day = oc["cand"][:, 0].astype(np.int64)
        day_all = oc_all["cand"][:, 0].astype(np.int64)
        close_all_min = oc_all["close_s"] // 60
        for sig, row in base.iterrows():
            members = np.flatnonzero(sg.mask(cf, row)).astype(np.int64)
            lo, hi = sg.WINDOWS[row["window"]]
            ref_members = np.flatnonzero((oc_all["cand"][:, 2] == int(row["side"])) & (close_all_min >= lo)
                                         & (close_all_min < hi)).astype(np.int64)
            for e in range(len(ex_ids)):
                slot = int(slot_r[e, int(row["ri"])])
                if slot < 0:
                    continue
                n, s, ss, w = seq_stats(day, oc["close_s"].astype(np.int64), oc["pnl"][:, 0, slot].astype(np.float64),
                                        oc["t_exit"][:, 0, slot].astype(np.int64), members)
                rn, rs, rss, rw = seq_stats(day_all, oc_all["close_s"].astype(np.int64),
                                            oc_all["pnl"][:, 0, slot].astype(np.float64),
                                            oc_all["t_exit"][:, 0, slot].astype(np.int64), ref_members)
                mean, t = stats_row(n, s, ss)
                rmean, rt = stats_row(rn, rs, rss)
                side_name = "long"
                if int(row["side"]) != 1:
                    side_name = "short"
                rows.append({"period": period, "side": side_name, "window": row["window"], "sig": int(sig),
                             "exit": ex_ids.loc[e, "exit_label"], "exit_family": ex_ids.loc[e, "family"],
                             "trades": n, "mean_pts": mean, "t": t, "win_rate": w / max(n, 1),
                             "ref_trades": rn, "ref_mean_pts": rmean, "diff_vs_ref": mean - rmean})
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(_paths.OUT, "window_check.csv"), index=False, float_format="%.4f")
    agg = res.groupby(["period", "side", "window"]).agg(
        trades_median=("trades", "median"),
        share_exits_positive=("mean_pts", lambda x: float((x > 0).mean())),
        median_mean_pts=("mean_pts", "median"),
        share_t_above_2=("t", lambda x: float((x > 2).mean())),
        median_ref_mean_pts=("ref_mean_pts", "median"),
        median_diff_vs_ref=("diff_vs_ref", "median"),
        share_beats_ref=("diff_vs_ref", lambda x: float((x > 0).mean())))
    agg = agg.reindex(pd.MultiIndex.from_product([["discovery", "validation"], ["long", "short"], WINDOW_ORDER]))
    pd.set_option("display.width", 250)
    print(agg.round(3).to_string())


if __name__ == "__main__":
    main()
