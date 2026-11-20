"""
Step p05: discovery statistics and FROZEN selection of the "previous range" study.

    - per cell (asset x session): configs with t > 2 against the null (main test), best t (information)
    - Benjamini-Hochberg on the 12 cells
    - selection in a cell that passes: best smoothed t (neighbour exits), mean > 0, >= 3 positive blocks of 4
    - no cell passes: the 3 best cells (smoothed t) go to validation for information
    - Deflated Sharpe of the best config and of the selections
Outputs: results/discovery_cells.csv, discovery_top_configs.csv, discovery_by_signal.csv,
         discovery_by_exit.csv, selection.json
"""
import json
import os

import numpy as np
import pandas as pd
from scipy.stats import norm

import _paths
import signals as sg
from engine import SL_LIST, TP_LIST, exit_table
from p04_grid import GRID_DIR, MIN_TRADES, load_disc

GAMMA = 0.5772156649
TP_FAMILY = [0, 0, 0, 1, 1, 1, 2, 2, 2, 2, 3]
SL_FAMILY = [0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 3]


def bh_adjust(p):
    p = np.asarray(p, dtype=np.float64)
    m = len(p)
    order = np.argsort(p)
    ranked = p[order] * m / (np.arange(m) + 1)
    adj = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty(m)
    out[order] = np.minimum(adj, 1.0)
    return out


def expected_max(n):
    if n <= 1:
        return 0.0
    return (1 - GAMMA) * norm.ppf(1 - 1.0 / n) + GAMMA * norm.ppf(1 - 1.0 / (n * np.e))


def deflated_sharpe(p, sr_var, n_trials):
    p = np.asarray(p, dtype=np.float64)
    T = len(p)
    sr = p.mean() / p.std(ddof=1)
    g3 = float(pd.Series(p).skew())
    g4 = float(pd.Series(p).kurt()) + 3.0
    sr0 = np.sqrt(sr_var) * expected_max(n_trials)
    den = np.sqrt(max(1 - g3 * sr + (g4 - 1) / 4.0 * sr * sr, 1e-12))
    return float(norm.cdf((sr - sr0) * np.sqrt(T - 1) / den)), float(sr), g3, g4


def neighbour_matrix(ex):
    n = len(ex)
    M = np.zeros((n, n))
    for a in range(n):
        for b in range(n):
            ta, sa, ma = ex[a][1], ex[a][2], ex[a][3]
            tb, sb, mb = ex[b][1], ex[b][2], ex[b][3]
            if ma != mb or TP_FAMILY[ta] != TP_FAMILY[tb] or SL_FAMILY[sa] != SL_FAMILY[sb]:
                continue
            if abs(ta - tb) <= 1 and abs(sa - sb) <= 1:
                M[a, b] = 1.0
    return M


def main():
    table = pd.read_csv(os.path.join(_paths.OUT, "signal_table.csv"), index_col="sig")
    ex = exit_table()
    labels = [r[4] for r in ex]
    n_ex = len(ex)
    cells = []
    T_all = np.full((len(table), n_ex), np.nan)
    N_all = np.zeros((len(table), n_ex))
    MEAN_all = np.full((len(table), n_ex), np.nan)
    SD_all = np.full((len(table), n_ex), np.nan)
    POS_all = np.zeros((len(table), n_ex))
    null_t2 = {}
    null_best = {}
    for cell in table["cell"].unique():
        a, s = cell.split("|")
        f = os.path.join(GRID_DIR, "grid_%s_%s.npz" % (a, s))
        if not os.path.exists(f):
            raise FileNotFoundError(f)
        z = np.load(f)
        sigs = z["sig"]
        T_all[sigs] = z["t"]
        N_all[sigs] = z["n"]
        MEAN_all[sigs] = z["mean"]
        SD_all[sigs] = z["sd"]
        POS_all[sigs] = (z["bmean"] > 0).sum(axis=2)
        null_t2[cell] = z["null_t2"]
        null_best[cell] = z["null_best"]
        cells.append(cell)
    EV = N_all >= MIN_TRADES
    obs_t2 = int(np.sum(EV & (T_all > 2)))
    obs_best = float(np.nanmax(np.where(EV, T_all, -np.inf)))
    run_t2 = np.sum([null_t2[c] for c in cells], axis=0)
    run_best = np.max([null_best[c] for c in cells], axis=0)
    summary = {"configs": int(len(table) * n_ex), "possible configs": int(len(table) * sum(r[8] for r in ex)),
               "evaluable configs": int(EV.sum()), "configs t > 2": obs_t2,
               "null: configs t > 2, median": float(np.median(run_t2)),
               "null: configs t > 2, 95th pct": float(np.percentile(run_t2, 95)),
               "p (count t > 2)": float(np.mean(run_t2 >= obs_t2)), "best t": obs_best,
               "null: best t, median": float(np.median(run_best)),
               "null: best t, 95th pct": float(np.percentile(run_best, 95)),
               "p (best t)": float(np.mean(run_best >= obs_best)),
               "share of evaluable configs with mean > 0": float(np.mean(MEAN_all[EV] > 0))}
    M = neighbour_matrix(ex)
    tz = np.where(EV, T_all, 0.0)
    cnt = EV.astype(np.float64) @ M.T
    with np.errstate(divide="ignore", invalid="ignore"):
        SM = (tz @ M.T) / cnt
    SM = np.where(EV, SM, np.nan)
    rows = []
    for cell in cells:
        sigs = np.flatnonzero(table["cell"].values == cell)
        ev = EV[sigs]
        c_t2 = int(np.sum(ev & (T_all[sigs] > 2)))
        row = {"cell": cell, "evaluable": int(ev.sum()), "configs_t>2": c_t2,
               "null_t2_median": float(np.median(null_t2[cell])), "null_t2_95": float(np.percentile(null_t2[cell], 95)),
               "p_count": float(np.mean(null_t2[cell] >= c_t2))}
        if ev.any():
            ob = float(np.nanmax(np.where(ev, T_all[sigs], -np.inf)))
            row.update({"best_t_raw": ob, "p_best_t": float(np.mean(null_best[cell] >= ob)),
                        "share_evaluable_mean>0": float(np.mean(MEAN_all[sigs][ev] > 0)),
                        "median_mean_ticks": float(np.median(MEAN_all[sigs][ev]))})
            sm = SM[sigs]
            a, b = np.unravel_index(np.nanargmax(sm), sm.shape)
            s_id = int(sigs[a])
            row.update({"sel_sig": s_id, "sel_slot": int(b), "sel_exit": labels[b], "sel_smoothed_t": float(sm[a, b]),
                        "sel_t": float(T_all[s_id, b]), "sel_n": int(N_all[s_id, b]),
                        "sel_mean_ticks": float(MEAN_all[s_id, b]), "sel_positive_blocks": int(POS_all[s_id, b])})
            for col in ["ref", "L", "mode", "min_dist_D"]:
                row["sel_" + col] = table.loc[s_id, col]
        rows.append(row)
    cdf = pd.DataFrame(rows)
    cdf["p_BH"] = bh_adjust(cdf["p_count"].values)
    official = (cdf["p_BH"] < 0.05) & (cdf["sel_positive_blocks"] >= 3) & (cdf["sel_mean_ticks"] > 0)
    cdf["to_validation"] = np.where(official, "officiel", "")
    if not official.any():
        for c in cdf.sort_values("sel_smoothed_t", ascending=False).head(3).index:
            cdf.loc[c, "to_validation"] = "info (top 3)"
    summary["cells passing BH"] = int(np.sum(cdf["p_BH"] < 0.05))
    summary["cells to validation (official)"] = int(official.sum())

    # Deflated Sharpe
    sr_all = (MEAN_all / SD_all)[EV]
    sr_var = float(np.var(sr_all[np.isfinite(sr_all)], ddof=1))
    best_flat = int(np.nanargmax(np.where(EV, T_all, -np.inf)))
    targets = [("best raw t", best_flat // n_ex, best_flat % n_ex)]
    for _, r in cdf[cdf["to_validation"] != ""].iterrows():
        targets.append(("selection " + r["cell"], int(r["sel_sig"]), int(r["sel_slot"])))
    dsr = []
    cache = {}
    for label, s_id, slot in targets:
        row = table.loc[s_id]
        if row["asset"] not in cache:
            cache[row["asset"]] = load_disc(row["asset"])
        ev, pnl = cache[row["asset"]]
        mem = sg.members(ev, row)
        p = pnl[mem, 0, slot].astype(np.float64)
        p = p[np.isfinite(p)]
        if len(p) != int(N_all[s_id, slot]) or abs(p.mean() - MEAN_all[s_id, slot]) > 1e-3:
            raise RuntimeError("trade list does not match the grid for " + label)
        d1, s1, g3, g4 = deflated_sharpe(p, sr_var, EV.sum())
        dsr.append({"which": label, "sig": s_id, "cell": row["cell"], "exit": labels[slot], "n": int(len(p)),
                    "mean_ticks": float(p.mean()), "t": float(T_all[s_id, slot]), "win_rate": float(np.mean(p > 0)),
                    "sharpe_per_trade": s1, "skew": g3, "kurtosis": g4, "DSR (N trials)": d1})
    summary["DSR"] = dsr
    summary["frozen_at"] = pd.Timestamp.now(tz="Europe/Brussels").isoformat(timespec="seconds")

    cdf.to_csv(os.path.join(_paths.OUT, "discovery_cells.csv"), index=False, float_format="%.4f")
    flat_t = np.where(EV, T_all, -np.inf).ravel()
    top = np.argsort(flat_t)[::-1][:60]
    top_rows = []
    for f in top:
        s_id = f // n_ex
        slot = f % n_ex
        r = table.loc[s_id].to_dict()
        r.update({"sig": int(s_id), "exit": labels[slot], "n": int(N_all[s_id, slot]),
                  "mean_ticks": float(MEAN_all[s_id, slot]), "t": float(T_all[s_id, slot]),
                  "smoothed_t": float(SM[s_id, slot]), "positive_blocks": int(POS_all[s_id, slot])})
        top_rows.append(r)
    pd.DataFrame(top_rows).to_csv(os.path.join(_paths.OUT, "discovery_top_configs.csv"), index=False,
                                  float_format="%.4f")
    by_sig = []
    for col in ["ref", "L", "mode", "min_dist_D", "session", "asset"]:
        for v, idx in table.groupby(col).groups.items():
            sigs = np.asarray(list(idx))
            ev = EV[sigs]
            by_sig.append({"dimension": col, "value": v, "evaluable": int(ev.sum()),
                           "share_mean>0": float(np.mean(MEAN_all[sigs][ev] > 0)),
                           "configs_t>2": int(np.sum(T_all[sigs][ev] > 2))})
    pd.DataFrame(by_sig).to_csv(os.path.join(_paths.OUT, "discovery_by_signal.csv"), index=False, float_format="%.4f")
    by_ex = []
    for kind, names in [("target", [tp[2] for tp in TP_LIST]), ("stop", [sl[2] for sl in SL_LIST]),
                        ("temps", ["flat", "60 min", "120 min"])]:
        for k, name in enumerate(names):
            if kind == "target":
                cols_e = [r[0] for r in ex if r[1] == k]
            elif kind == "stop":
                cols_e = [r[0] for r in ex if r[2] == k]
            else:
                cols_e = [r[0] for r in ex if r[3] == k]
            ev = EV[:, cols_e]
            by_ex.append({"kind": kind, "value": name, "evaluable": int(ev.sum()),
                          "share_mean>0": float(np.mean(MEAN_all[:, cols_e][ev] > 0)),
                          "configs_t>2": int(np.sum(T_all[:, cols_e][ev] > 2))})
    pd.DataFrame(by_ex).to_csv(os.path.join(_paths.OUT, "discovery_by_exit.csv"), index=False, float_format="%.4f")
    with open(os.path.join(_paths.OUT, "selection.json"), "w") as fh:
        json.dump({"summary": summary, "selected": cdf[cdf["to_validation"] != ""].to_dict("records")}, fh, indent=1,
                  default=str)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    print(json.dumps({k: v for k, v in summary.items() if k != "DSR"}, indent=1, default=str))
    print(pd.DataFrame(dsr).round(3).to_string(index=False))
    cols = ["cell", "evaluable", "configs_t>2", "null_t2_median", "null_t2_95", "p_count", "best_t_raw", "p_best_t",
            "p_BH", "share_evaluable_mean>0", "median_mean_ticks", "to_validation"]
    print(cdf[cols].round(3).to_string(index=False))
    cols = ["cell", "sel_ref", "sel_L", "sel_mode", "sel_min_dist_D", "sel_exit", "sel_smoothed_t", "sel_t", "sel_n",
            "sel_mean_ticks", "sel_positive_blocks"]
    print(cdf[cols].round(3).to_string(index=False))
    print(pd.DataFrame(by_sig).round(3).to_string(index=False))
    print(pd.DataFrame(by_ex).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
