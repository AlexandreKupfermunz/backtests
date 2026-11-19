"""
Step f07: discovery statistics and FROZEN selection (pre-registration 'statistics').

    - null test per cell (16 cells = family x side), Benjamini-Hochberg
    - global: configs with t > 2 and best t against the null
    - selection in each cell: best smoothed t (neighbour exits of the same exit family), signal fixed
    - stability: 4 blocks of discovery days, at least 3 positive
    - Deflated Sharpe Ratio of the best config
Outputs: results/discovery_cells.csv, discovery_top_configs.csv, discovery_by_family.csv, selection.json
"""
import glob
import json
import os

import numpy as np
import pandas as pd
from scipy.stats import norm

import _paths
import fp_signals as sg
import fp_trades
from f05_outcomes import load_candles
from f06_grid import GRID_DIR, MIN_TRADES

GAMMA = 0.5772156649


def bh_adjust(p, m):
    p = np.asarray(p, dtype=np.float64)
    full = np.concatenate([p, np.ones(max(m - len(p), 0))])
    order = np.argsort(full)
    ranked = full[order] * m / (np.arange(m) + 1)
    adj = np.minimum.accumulate(ranked[::-1])[::-1]
    adj = np.minimum(adj, 1.0)
    out = np.empty(m)
    out[order] = adj
    return out[:len(p)]


def expected_max(n):
    if n <= 1:
        return 0.0
    return (1 - GAMMA) * norm.ppf(1 - 1.0 / n) + GAMMA * norm.ppf(1 - 1.0 / (n * np.e))


def n_effective(target):
    lo = 1.0
    hi = 1e12
    for _ in range(300):
        mid = np.sqrt(lo * hi)
        if expected_max(mid) < target:
            lo = mid
        else:
            hi = mid
    return mid


def deflated_sharpe(p, sr_var, n_trials):
    p = np.asarray(p, dtype=np.float64)
    T = len(p)
    sr = p.mean() / p.std(ddof=1)
    g3 = float(pd.Series(p).skew())
    g4 = float(pd.Series(p).kurt()) + 3.0
    sr0 = np.sqrt(sr_var) * expected_max(n_trials)
    den = np.sqrt(max(1 - g3 * sr + (g4 - 1) / 4.0 * sr * sr, 1e-12))
    return float(norm.cdf((sr - sr0) * np.sqrt(T - 1) / den)), float(sr), float(sr0), g3, g4


def neighbour_matrix(ex_ids):
    n = len(ex_ids)
    M = np.zeros((n, n))
    fam = ex_ids["family"].values
    i1 = ex_ids["i1"].values
    i2 = ex_ids["i2"].values
    for a in range(n):
        for b in range(n):
            if fam[a] == fam[b] and abs(i1[a] - i1[b]) <= 1 and abs(i2[a] - i2[b]) <= 1:
                M[a, b] = 1.0
    return M


def main():
    files = sorted(glob.glob(os.path.join(GRID_DIR, "chunk_*.npz")))
    parts = {k: [] for k in ["sig", "exit_id", "n", "mean", "sd", "t", "bmean"]}
    null_best = None
    run_t2 = None
    cells = None
    for f in files:
        z = np.load(f)
        for k in parts:
            parts[k].append(z[k])
        if null_best is None:
            null_best = z["null_best"].astype(np.float64)
            run_t2 = z["run_t2"].astype(np.float64)
            cells = [str(c) for c in z["cells"]]
        else:
            null_best = np.maximum(null_best, z["null_best"])
            run_t2 += z["run_t2"]
    g = {k: np.concatenate(v) for k, v in parts.items()}
    table = pd.read_csv(os.path.join(_paths.OUT, "signal_configs.csv"), index_col="sig")
    ex_ids = pd.read_csv(os.path.join(_paths.OUT, "exit_ids.csv"), index_col="exit_id")
    n_ex = len(ex_ids)
    n_sig = len(table)
    if len(g["sig"]) != n_sig * n_ex:
        raise RuntimeError("missing chunks: %d configs instead of %d" % (len(g["sig"]), n_sig * n_ex))
    order = np.lexsort((g["exit_id"], g["sig"]))
    for k in g:
        g[k] = g[k][order]
    T = g["t"].reshape(n_sig, n_ex).astype(np.float64)
    N = g["n"].reshape(n_sig, n_ex)
    MEAN = g["mean"].reshape(n_sig, n_ex)
    POS = (g["bmean"] > 0).sum(axis=1).reshape(n_sig, n_ex)
    EV = N >= MIN_TRADES
    obs_t2 = int(np.sum(EV & (T > 2)))
    obs_best = float(np.nanmax(np.where(EV, T, -np.inf)))
    run_best = null_best.max(axis=0)
    summary = {"configs": int(n_sig * n_ex), "evaluable configs": int(EV.sum()), "configs t > 2": obs_t2,
               "null: configs t > 2, median": float(np.median(run_t2)),
               "null: configs t > 2, 95th pct": float(np.percentile(run_t2, 95)),
               "p (count t > 2)": float(np.mean(run_t2 >= obs_t2)), "best t": obs_best,
               "null: best t, median": float(np.median(run_best)),
               "null: best t, 95th pct": float(np.percentile(run_best, 95)),
               "p (best t)": float(np.mean(run_best >= obs_best)),
               "share of evaluable configs with mean > 0": float(np.mean(MEAN[EV] > 0))}
    M = neighbour_matrix(ex_ids)
    tz = np.where(EV, T, 0.0)
    cnt = EV.astype(np.float64) @ M.T
    with np.errstate(divide="ignore", invalid="ignore"):
        SM = (tz @ M.T) / cnt
    SM = np.where(EV, SM, np.nan)
    rows = []
    for ci, cell in enumerate(cells):
        sigs = np.flatnonzero(table["cell"].values == cell)
        ev = EV[sigs]
        if ev.any():
            ob = float(np.nanmax(np.where(ev, T[sigs], -np.inf)))
        else:
            ob = -np.inf
        if np.isfinite(ob):
            p = float(np.mean(null_best[ci] >= ob))
        else:
            p = 1.0
        row = {"cell": cell, "signals": int(len(sigs)), "configs": int(len(sigs) * n_ex), "evaluable": int(ev.sum()),
               "best_t_raw": ob, "p_null": p}
        if ev.any():
            row["share_evaluable_mean>0"] = float(np.mean(MEAN[sigs][ev] > 0))
            sm = SM[sigs]
            a, b = np.unravel_index(np.nanargmax(sm), sm.shape)
            s_id = int(sigs[a])
            row.update({"sel_sig": s_id, "sel_exit_id": int(b), "sel_exit": ex_ids.loc[b, "exit_label"],
                        "sel_smoothed_t": float(sm[a, b]), "sel_t": float(T[s_id, b]), "sel_n": int(N[s_id, b]),
                        "sel_mean_pts": float(MEAN[s_id, b]), "sel_positive_blocks": int(POS[s_id, b])})
            for col in ["family", "side", "r_ticks", "va_pct", "pos", "va_width_atr", "window", "filter"]:
                row["sel_" + col] = table.loc[s_id, col]
        rows.append(row)
    cdf = pd.DataFrame(rows)
    cdf["p_BH"] = bh_adjust(cdf["p_null"].values, len(cells))
    official = (cdf["p_BH"] < 0.05) & (cdf["sel_positive_blocks"] >= 3) & (cdf["sel_mean_pts"] > 0)
    cdf["to_validation"] = np.where(official, "officiel", "")
    if not official.any():
        for c in cdf.sort_values("sel_smoothed_t", ascending=False).head(3).index:
            cdf.loc[c, "to_validation"] = "info (top 3)"
    summary["cells passing BH"] = int(np.sum(cdf["p_BH"] < 0.05))
    summary["cells to validation (official)"] = int(official.sum())

    # Deflated Sharpe of the best config and of the selected ones
    cd = load_candles()
    z = np.load(os.path.join(_paths.WORK, "outcomes_disc.npz"))
    cand = z["cand"]
    cf = sg.CandFeatures(cd, cand)
    from f06_grid import exit_ids as make_exit_ids
    slots = pd.read_csv(os.path.join(_paths.OUT, "exit_slots.csv"), index_col="slot")
    _, slot_r = make_exit_ids(slots)
    sr_all = (MEAN / g["sd"].reshape(n_sig, n_ex))[EV]
    sr_var = float(np.var(sr_all, ddof=1))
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
        members = np.flatnonzero(sg.mask(cf, row))
        tr = fp_trades.trades_for(cand, z["close_s"], z["pnl"], z["t_exit"], members, slot_r[e_id, int(row["ri"])])
        if len(tr) != int(N[s_id, e_id]) or abs(tr["pnl"].mean() - MEAN[s_id, e_id]) > 1e-3:
            raise RuntimeError("trade list does not match the grid for " + label)
        d1, s1, s0a, g3, g4 = deflated_sharpe(tr["pnl"].values, sr_var, EV.sum())
        d2, _, s0b, _, _ = deflated_sharpe(tr["pnl"].values, sr_var, n_eff)
        dsr.append({"which": label, "sig": s_id, "exit": ex_ids.loc[e_id, "exit_label"], "cell": row["cell"],
                    "n": int(len(tr)), "mean_pts": float(tr["pnl"].mean()), "t": float(T[s_id, e_id]),
                    "sharpe_per_trade": s1, "skew": g3, "kurtosis": g4, "DSR (N trials)": d1, "DSR (N effective)": d2})
    summary["DSR"] = dsr
    summary["frozen_at"] = pd.Timestamp.now(tz="Europe/Brussels").isoformat(timespec="seconds")

    cdf.to_csv(os.path.join(_paths.OUT, "discovery_cells.csv"), index=False, float_format="%.4f")
    flat_t = np.where(EV, T, -np.inf).ravel()
    top = np.argsort(flat_t)[::-1][:60]
    top_rows = []
    for f in top:
        s_id = f // n_ex
        e_id = f % n_ex
        r = table.loc[s_id].to_dict()
        r.update({"sig": int(s_id), "exit": ex_ids.loc[e_id, "exit_label"], "n": int(N[s_id, e_id]),
                  "mean_pts": float(MEAN[s_id, e_id]), "t": float(T[s_id, e_id]), "smoothed_t": float(SM[s_id, e_id]),
                  "positive_blocks": int(POS[s_id, e_id])})
        top_rows.append(r)
    pd.DataFrame(top_rows).to_csv(os.path.join(_paths.OUT, "discovery_top_configs.csv"), index=False,
                                  float_format="%.4f")
    fam_rows = []
    for (fam, side), idx in table.groupby(["family", "side"]).groups.items():
        sigs = np.asarray(list(idx))
        ev = EV[sigs]
        fam_rows.append({"family": fam, "side": side, "evaluable": int(ev.sum()),
                         "share_mean>0": float(np.mean(MEAN[sigs][ev] > 0)),
                         "median_mean_pts": float(np.median(MEAN[sigs][ev])), "best_t": float(np.max(T[sigs][ev])),
                         "configs_t>2": int(np.sum(T[sigs][ev] > 2))})
    exf = []
    for fam_e in ex_ids["family"].unique():
        cols_e = np.flatnonzero(ex_ids["family"].values == fam_e)
        ev = EV[:, cols_e]
        exf.append({"exit_family": fam_e, "evaluable": int(ev.sum()),
                    "share_mean>0": float(np.mean(MEAN[:, cols_e][ev] > 0)),
                    "median_mean_pts": float(np.median(MEAN[:, cols_e][ev]))})
    pd.DataFrame(fam_rows).to_csv(os.path.join(_paths.OUT, "discovery_by_family.csv"), index=False, float_format="%.4f")
    pd.DataFrame(exf).to_csv(os.path.join(_paths.OUT, "discovery_by_exit_family.csv"), index=False,
                             float_format="%.4f")
    with open(os.path.join(_paths.OUT, "selection.json"), "w") as fh:
        json.dump({"summary": summary, "selected": cdf[cdf["to_validation"] != ""].to_dict("records")}, fh, indent=1,
                  default=str)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    print(json.dumps(summary, indent=1, default=str))
    cols = ["cell", "evaluable", "share_evaluable_mean>0", "best_t_raw", "p_null", "p_BH", "sel_smoothed_t", "sel_t",
            "sel_n", "sel_mean_pts", "sel_positive_blocks", "sel_window", "sel_r_ticks", "sel_va_pct", "sel_pos",
            "sel_filter", "sel_exit", "to_validation"]
    print(cdf[cols].round(3).to_string(index=False))
    print(pd.DataFrame(fam_rows).round(3).to_string(index=False))
    print(pd.DataFrame(exf).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
