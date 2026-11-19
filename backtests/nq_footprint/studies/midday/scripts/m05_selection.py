"""
Step m05: discovery statistics and FROZEN selection of the midday study.

    - per cell (8): number of configs with t > 2 against the null (main test), best t (information), BH on the 8 cells
    - global: configs with t > 2 and best t against the null
    - selection in a cell that passes: best smoothed t, mean > 0, >= 3 positive blocks of 4
    - if no cell passes: the 3 best cells (smoothed t) go to validation for information
    - Deflated Sharpe of the best config and of the selections
Outputs: results/discovery_cells.csv, discovery_top_configs.csv, discovery_by_measure.csv,
         discovery_by_exit_family.csv, selection.json
"""
import glob
import json
import os

import numpy as np
import pandas as pd

import _mpaths
import fp_trades
import m_signals as ms
from f07_selection import bh_adjust, deflated_sharpe, n_effective, neighbour_matrix
from m04_grid import GRID_DIR, MIN_TRADES, kept_exits


def load_grid():
    files = sorted(glob.glob(os.path.join(GRID_DIR, "chunk_*.npz")))
    parts = {k: [] for k in ["sig", "exit_id", "n", "mean", "sd", "t", "bmean"]}
    null_best = None
    null_t2 = None
    cells = None
    for f in files:
        z = np.load(f)
        for k in parts:
            parts[k].append(z[k])
        if null_best is None:
            null_best = z["null_best"].astype(np.float64)
            null_t2 = z["null_t2"].astype(np.float64)
            cells = [str(c) for c in z["cells"]]
        else:
            null_best = np.maximum(null_best, z["null_best"])
            null_t2 = null_t2 + z["null_t2"]
    g = {k: np.concatenate(v) for k, v in parts.items()}
    order = np.lexsort((g["exit_id"], g["sig"]))
    for k in g:
        g[k] = g[k][order]
    return g, null_best, null_t2, cells


def main():
    g, null_best, null_t2, cells = load_grid()
    table = pd.read_csv(os.path.join(_mpaths.M_OUT, "signal_table.csv"), index_col="sig")
    ex_k, slot_r = kept_exits()
    n_ex = len(ex_k)
    n_sig = len(table)
    if len(g["sig"]) != n_sig * n_ex:
        raise RuntimeError("missing chunks: %d configs instead of %d" % (len(g["sig"]), n_sig * n_ex))
    T = g["t"].reshape(n_sig, n_ex).astype(np.float64)
    N = g["n"].reshape(n_sig, n_ex)
    MEAN = g["mean"].reshape(n_sig, n_ex)
    SD = g["sd"].reshape(n_sig, n_ex)
    POS = (g["bmean"] > 0).sum(axis=1).reshape(n_sig, n_ex)
    EV = N >= MIN_TRADES
    obs_t2 = int(np.sum(EV & (T > 2)))
    obs_best = float(np.nanmax(np.where(EV, T, -np.inf)))
    run_t2 = null_t2.sum(axis=0)
    run_best = null_best.max(axis=0)
    summary = {"configs": int(n_sig * n_ex), "evaluable configs": int(EV.sum()), "configs t > 2": obs_t2,
               "null: configs t > 2, median": float(np.median(run_t2)),
               "null: configs t > 2, 95th pct": float(np.percentile(run_t2, 95)),
               "p (count t > 2)": float(np.mean(run_t2 >= obs_t2)), "best t": obs_best,
               "null: best t, median": float(np.median(run_best)),
               "null: best t, 95th pct": float(np.percentile(run_best, 95)),
               "p (best t)": float(np.mean(run_best >= obs_best)),
               "share of evaluable configs with mean > 0": float(np.mean(MEAN[EV] > 0)),
               "median mean of evaluable configs (pts)": float(np.median(MEAN[EV]))}
    M = neighbour_matrix(ex_k)
    tz = np.where(EV, T, 0.0)
    cnt = EV.astype(np.float64) @ M.T
    with np.errstate(divide="ignore", invalid="ignore"):
        SM = (tz @ M.T) / cnt
    SM = np.where(EV, SM, np.nan)
    rows = []
    for ci, cell in enumerate(cells):
        sigs = np.flatnonzero(table["cell"].values == cell)
        ev = EV[sigs]
        c_t2 = int(np.sum(ev & (T[sigs] > 2)))
        row = {"cell": cell, "signals": int(len(sigs)), "configs": int(len(sigs) * n_ex), "evaluable": int(ev.sum()),
               "configs_t>2": c_t2, "null_t2_median": float(np.median(null_t2[ci])),
               "null_t2_95": float(np.percentile(null_t2[ci], 95)),
               "p_count": float(np.mean(null_t2[ci] >= c_t2))}
        if ev.any():
            ob = float(np.nanmax(np.where(ev, T[sigs], -np.inf)))
            row["best_t_raw"] = ob
            row["p_best_t"] = float(np.mean(null_best[ci] >= ob))
            row["share_evaluable_mean>0"] = float(np.mean(MEAN[sigs][ev] > 0))
            row["median_mean_pts"] = float(np.median(MEAN[sigs][ev]))
            sm = SM[sigs]
            a, b = np.unravel_index(np.nanargmax(sm), sm.shape)
            s_id = int(sigs[a])
            row.update({"sel_sig": s_id, "sel_exit_id": int(b), "sel_exit": ex_k.loc[b, "exit_label"],
                        "sel_exit_family": ex_k.loc[b, "family"], "sel_smoothed_t": float(sm[a, b]),
                        "sel_t": float(T[s_id, b]), "sel_n": int(N[s_id, b]), "sel_mean_pts": float(MEAN[s_id, b]),
                        "sel_positive_blocks": int(POS[s_id, b])})
            for col in ["event", "logic", "side", "group", "measure", "measure_thr", "speed", "speed_thr"]:
                row["sel_" + col] = table.loc[s_id, col]
        else:
            row["p_best_t"] = 1.0
        rows.append(row)
    cdf = pd.DataFrame(rows)
    cdf["p_BH"] = bh_adjust(cdf["p_count"].values, len(cells))
    official = (cdf["p_BH"] < 0.05) & (cdf["sel_positive_blocks"] >= 3) & (cdf["sel_mean_pts"] > 0)
    cdf["to_validation"] = np.where(official, "officiel", "")
    if not official.any():
        for c in cdf.sort_values("sel_smoothed_t", ascending=False).head(3).index:
            cdf.loc[c, "to_validation"] = "info (top 3)"
    summary["cells passing BH"] = int(np.sum(cdf["p_BH"] < 0.05))
    summary["cells to validation (official)"] = int(official.sum())

    # Deflated Sharpe
    z = np.load(os.path.join(_mpaths.M_WORK, "outcomes_disc.npz"))
    cand = z["cand"]
    cm = ms.CandMeasures(cand)
    sr_all = (MEAN / SD)[EV]
    sr_var = float(np.var(sr_all[np.isfinite(sr_all)], ddof=1))
    n_eff = float(n_effective(summary["null: best t, median"]))
    summary["DSR: N trials"] = int(EV.sum())
    summary["DSR: N effective (from null)"] = n_eff
    best_flat = int(np.nanargmax(np.where(EV, T, -np.inf)))
    targets = [("best raw t", best_flat // n_ex, best_flat % n_ex)]
    for _, r in cdf[cdf["to_validation"] != ""].iterrows():
        targets.append(("selection " + r["cell"], int(r["sel_sig"]), int(r["sel_exit_id"])))
    dsr = []
    for label, s_id, e_id in targets:
        row = table.loc[s_id]
        members = np.flatnonzero(ms.mask(cm, row))
        tr = fp_trades.trades_for(cand, z["close_s"], z["pnl"], z["t_exit"], members, slot_r[e_id, int(row["ri"])])
        if len(tr) != int(N[s_id, e_id]) or abs(tr["pnl"].mean() - MEAN[s_id, e_id]) > 1e-3:
            raise RuntimeError("trade list does not match the grid for " + label)
        d1, s1, _, g3, g4 = deflated_sharpe(tr["pnl"].values, sr_var, EV.sum())
        d2, _, _, _, _ = deflated_sharpe(tr["pnl"].values, sr_var, n_eff)
        dsr.append({"which": label, "sig": s_id, "exit": ex_k.loc[e_id, "exit_label"], "cell": row["cell"],
                    "n": int(len(tr)), "mean_pts": float(tr["pnl"].mean()), "t": float(T[s_id, e_id]),
                    "win_rate": float(np.mean(tr["pnl"].values > 0)), "sharpe_per_trade": s1, "skew": g3,
                    "kurtosis": g4, "DSR (N trials)": d1, "DSR (N effective)": d2})
    summary["DSR"] = dsr
    summary["frozen_at"] = pd.Timestamp.now(tz="Europe/Brussels").isoformat(timespec="seconds")

    cdf.to_csv(os.path.join(_mpaths.M_OUT, "discovery_cells.csv"), index=False, float_format="%.4f")
    flat_t = np.where(EV, T, -np.inf).ravel()
    top = np.argsort(flat_t)[::-1][:60]
    top_rows = []
    for f in top:
        s_id = f // n_ex
        e_id = f % n_ex
        r = table.loc[s_id].to_dict()
        r.update({"sig": int(s_id), "exit": ex_k.loc[e_id, "exit_label"], "n": int(N[s_id, e_id]),
                  "mean_pts": float(MEAN[s_id, e_id]), "t": float(T[s_id, e_id]), "smoothed_t": float(SM[s_id, e_id]),
                  "positive_blocks": int(POS[s_id, e_id])})
        top_rows.append(r)
    pd.DataFrame(top_rows).to_csv(os.path.join(_mpaths.M_OUT, "discovery_top_configs.csv"), index=False,
                                  float_format="%.4f")
    meas_rows = []
    for (ev_name, logic, measure), idx in table.groupby(["event", "logic", "measure"]).groups.items():
        sigs = np.asarray(list(idx))
        ev = EV[sigs]
        meas_rows.append({"event": ev_name, "logic": logic, "measure": measure, "evaluable": int(ev.sum()),
                          "share_mean>0": float(np.mean(MEAN[sigs][ev] > 0)),
                          "median_mean_pts": float(np.median(MEAN[sigs][ev])),
                          "best_t": float(np.max(T[sigs][ev])), "configs_t>2": int(np.sum(T[sigs][ev] > 2))})
    exf = []
    for fam_e in ex_k["family"].unique():
        cols_e = np.flatnonzero(ex_k["family"].values == fam_e)
        ev = EV[:, cols_e]
        exf.append({"exit_family": fam_e, "evaluable": int(ev.sum()),
                    "share_mean>0": float(np.mean(MEAN[:, cols_e][ev] > 0)),
                    "median_mean_pts": float(np.median(MEAN[:, cols_e][ev]))})
    pd.DataFrame(meas_rows).to_csv(os.path.join(_mpaths.M_OUT, "discovery_by_measure.csv"), index=False,
                                   float_format="%.4f")
    pd.DataFrame(exf).to_csv(os.path.join(_mpaths.M_OUT, "discovery_by_exit_family.csv"), index=False,
                             float_format="%.4f")
    with open(os.path.join(_mpaths.M_OUT, "selection.json"), "w") as fh:
        json.dump({"summary": summary, "selected": cdf[cdf["to_validation"] != ""].to_dict("records")}, fh, indent=1,
                  default=str)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    print(json.dumps(summary, indent=1, default=str))
    cols = ["cell", "evaluable", "configs_t>2", "null_t2_median", "null_t2_95", "p_count", "best_t_raw", "p_best_t",
            "p_BH", "share_evaluable_mean>0", "median_mean_pts", "to_validation"]
    print(cdf[cols].round(3).to_string(index=False))
    cols = ["cell", "sel_measure", "sel_measure_thr", "sel_speed", "sel_speed_thr", "sel_exit", "sel_smoothed_t",
            "sel_t", "sel_n", "sel_mean_pts", "sel_positive_blocks"]
    print(cdf[cols].round(3).to_string(index=False))
    print(pd.DataFrame(meas_rows).round(3).to_string(index=False))
    print(pd.DataFrame(exf).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
