"""
Step f09: robustness of the configs checked in validation (pre-registration 'robustness_selected_only').

Scenarios (each needs its outcome file from f05, and nq_candles_<M>.npz from f03 for the other methods):
    base           delay 1 s, 1 tick, target passed by 1 tick
    d2, d3, d5     delay 2, 3, 5 s                      (f05 <period> delay=2 ...)
    slip2          2 ticks per market / stop order      (f05 <period> slip=2)
    touch          target filled when touched           (f05 <period> touch=1)
    M1, M3         other footprint reconstructions      (f03 M1 ; f05 <period> method=M1)
    nq_mini        base trades with NQ mini costs (commission 4.50 $ for 20 $ per point = 0.225 point)
Also by year, and for "small target / wide stop" exits the win rate against the random-walk win rate
SL / (TP + SL) (the t of such skewed trades is not reliable).
Output: results/robustness.csv
"""
import json
import os

import numpy as np
import pandas as pd

import _paths
import fp_signals as sg
import fp_trades
from f05_outcomes import load_candles
from f06_grid import exit_ids as make_exit_ids

SCEN = [("base", "", ""), ("delai 2 s", "_d2_s1", ""), ("delai 3 s", "_d3_s1", ""), ("delai 5 s", "_d5_s1", ""),
        ("2 ticks", "_d1_s2", ""), ("target on touch", "_touch", ""), ("reconstruction M1", "_M1", "_M1"),
        ("reconstruction M3", "_M3", "_M3")]


def main():
    sel = json.load(open(os.path.join(_paths.OUT, "selection.json")))["selected"]
    table = pd.read_csv(os.path.join(_paths.OUT, "signal_configs.csv"), index_col="sig")
    slots = pd.read_csv(os.path.join(_paths.OUT, "exit_slots.csv"), index_col="slot")
    ex_ids, slot_r = make_exit_ids(slots)
    rows = []
    cds = {}
    for label, otag, ctag in SCEN:
        if ctag not in cds:
            cds[ctag] = load_candles(ctag)
        cd = cds[ctag]
        days = pd.DatetimeIndex(cd["days_ns"].astype("datetime64[ns]"))
        for period, ptag in [("discovery", "disc"), ("validation", "val")]:
            path = os.path.join(_paths.WORK, "outcomes_%s%s.npz" % (ptag, otag))
            if not os.path.exists(path):
                print("missing", path)
                continue
            z = np.load(path)
            cand = z["cand"]
            cf = sg.CandFeatures(cd, cand)
            n_days = len(np.unique(cand[:, 0]))
            for s in sel:
                row = table.loc[int(s["sel_sig"])]
                slot = int(slot_r[int(s["sel_exit_id"]), int(row["ri"])])
                members = np.flatnonzero(sg.mask(cf, row))
                tr = fp_trades.trades_for(cand, z["close_s"], z["pnl"], z["t_exit"], members, slot)
                r = {"cell": s["cell"], "period": period, "scenario": label}
                r.update(fp_trades.summary(tr, n_days))
                rows.append(r)
                if label == "base":
                    r2 = {"cell": s["cell"], "period": period, "scenario": "couts NQ mini"}
                    tr2 = tr.copy()
                    tr2["pnl"] = tr2["pnl"] + 0.75 - 0.225
                    r2.update(fp_trades.summary(tr2, n_days))
                    rows.append(r2)
                    yrs = days[tr["d"].values].year
                    for y in sorted(set(yrs)):
                        r3 = {"cell": s["cell"], "period": period, "scenario": "annee %d" % y}
                        r3.update(fp_trades.summary(tr[yrs == y], n_days))
                        rows.append(r3)
                    ex = slots.loc[slot]
                    if ex["type"] == 2:
                        p_rw = (ex["a"] / 100.0) / (ex["a"] / 100.0 + ex["b"] / 100.0)
                        wins = int(np.sum(tr["pnl"] > 0))
                        from scipy.stats import binom
                        r4 = {"cell": s["cell"], "period": period, "scenario": "win rate against a random walk",
                              "trades": int(len(tr)), "win_rate": float(wins / max(len(tr), 1)),
                              "random_walk_win_rate": float(p_rw),
                              "binomial_p_one_sided": float(binom.sf(wins - 1, len(tr), p_rw))}
                        rows.append(r4)
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(_paths.OUT, "robustness.csv"), index=False, float_format="%.4f")
    pd.set_option("display.width", 250)
    pd.set_option("display.max_rows", 300)
    cols = ["cell", "period", "scenario", "trades", "mean_pts", "t", "win_rate", "max_drawdown_pts",
            "random_walk_win_rate", "binomial_p_one_sided"]
    cols = [c for c in cols if c in res.columns]
    print(res[cols].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
