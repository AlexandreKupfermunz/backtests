"""
Step p03: discovery. t of every config, null test (2 000 mirror coins per day), Benjamini-Hochberg over the
4 cells, smoothing, 4 blocks, Deflated Sharpe, FROZEN selection (results/selection.json).

    run: python p03_discovery.py
    out: results/discovery_cells.csv, results/discovery_top_configs.csv, results/selection.json,
         data_cache/disc_configs_<cell>.parquet
"""
import json
import time

import numpy as np
import pandas as pd

import _paths
from grid_def import FILTERS, signals, stops, targets
from markets import CELLS, CONTRACTS
from stats import all_t, bh, deflated_sharpe, null_counts

N_RUNS = 2000
MIN_N = 50
SEED = 20261121


def cell_matrices(cell, slip, period):
    """R, M (net $ per day for 1 contract), MASK [config, day] for the days of one period."""
    ct = CONTRACTS[cell]
    g = np.load(_paths.WORK + "/grid_%s_s%d.npz" % (ct.asset, slip))
    per = g["period"]
    keep = per == period
    pnl = g["pnl"][:, :, :, keep, :]
    ntr = g["ntr"][:, :, :, keep]
    side1 = g["side1"][:, keep]
    small = g["small"][keep]
    night = g["night"][keep]
    dates = g["dates"][keep]
    n_sig, n_sl, n_tp, nd, _ = pnl.shape
    real = pnl[..., 0] * ct.tick_value - ntr * ct.comm_rt
    mirr = pnl[..., 1] * ct.tick_value - ntr * ct.comm_rt
    traded = ntr > 0
    fmask = np.zeros((n_sig, len(FILTERS), nd), dtype=bool)
    for s in range(n_sig):
        fmask[s, 0] = True
        fmask[s, 1] = small == 1
        fmask[s, 2] = small == 0
        fmask[s, 3] = (side1[s] == night) & (night != 0)
        fmask[s, 4] = (side1[s] == -night) & (night != 0)
    n_cfg = n_sig * n_sl * n_tp * len(FILTERS)
    R = np.empty((n_cfg, nd), dtype=np.float64)
    M = np.empty((n_cfg, nd), dtype=np.float64)
    MASK = np.empty((n_cfg, nd), dtype=bool)
    k = 0
    for s in range(n_sig):
        for i in range(n_sl):
            for j in range(n_tp):
                for f in range(len(FILTERS)):
                    R[k] = real[s, i, j]
                    M[k] = mirr[s, i, j]
                    MASK[k] = traded[s, i, j] & fmask[s, f]
                    k += 1
    return R, M, MASK, dates


def config_index(n_sl, n_tp, n_f):
    rows = []
    for s in range(48):
        for i in range(n_sl):
            for j in range(n_tp):
                for f in range(n_f):
                    rows.append((s, i, j, f))
    return np.array(rows)


def smooth(tab, t, sl_fam, tp_fam, n_sl, n_tp, n_f):
    """mean of t over the config and its neighbours (adjacent stop in the same family, adjacent target in
    the same family), same signal and filter. NaN neighbours are ignored."""
    T = t.reshape(48, n_sl, n_tp, n_f)
    out = np.full(T.shape, np.nan)
    for s in range(48):
        for i in range(n_sl):
            for j in range(n_tp):
                for f in range(n_f):
                    if np.isnan(T[s, i, j, f]):
                        continue
                    vals = [T[s, i, j, f]]
                    for di in [-1, 1]:
                        ii = i + di
                        if 0 <= ii < n_sl and sl_fam[ii] == sl_fam[i] and not np.isnan(T[s, ii, j, f]):
                            vals.append(T[s, ii, j, f])
                    for dj in [-1, 1]:
                        jj = j + dj
                        if 0 <= jj < n_tp and tp_fam[jj] == tp_fam[j] and not np.isnan(T[s, i, jj, f]):
                            vals.append(T[s, i, jj, f])
                    out[s, i, j, f] = np.mean(vals)
    return out.reshape(-1)


def blocks_positive(R, MASK, dates):
    nd = len(dates)
    edges = np.linspace(0, nd, 5).astype(int)
    pos = np.zeros(R.shape[0], dtype=np.int64)
    for b in range(4):
        a = edges[b]
        e = edges[b + 1]
        s = np.where(MASK[:, a:e], R[:, a:e], 0.0).sum(axis=1)
        pos += (s > 0).astype(np.int64)
    return pos


def main():
    t0 = time.time()
    sig, sig_lab = signals()
    rng = np.random.default_rng(SEED)
    cells = []
    tops = []
    selection = {"frozen_at": pd.Timestamp.now(tz="Europe/Brussels").isoformat(), "cells": {}}
    pcell = {}
    for cell in CELLS:
        ct = CONTRACTS[cell]
        st, st_lab, st_fam = stops(ct.asset)
        tp, tp_lab, tp_fam = targets(ct.asset)
        R, M, MASK, dates = cell_matrices(cell, 1, "disc")
        n_sl = st.shape[0]
        n_tp = tp.shape[0]
        n_f = len(FILTERS)
        idx = config_index(n_sl, n_tp, n_f)
        t, n, mean = all_t(R, MASK, MIN_N)
        coins = rng.random((N_RUNS, R.shape[1])) < 0.5
        cnt, best = null_counts(R, M, MASK, coins, MIN_N, 2.0)
        real_cnt = int(np.nansum(t > 2))
        p = float((np.sum(cnt >= real_cnt) + 1) / (N_RUNS + 1))
        ts = smooth(idx, t, st_fam, tp_fam, n_sl, n_tp, n_f)
        pos = blocks_positive(R, MASK, dates)
        ok = ~np.isnan(t)
        sr = np.full(len(t), np.nan)
        for k in np.flatnonzero(ok):
            x = R[k][MASK[k]]
            sr[k] = x.mean() / x.std(ddof=1)
        var_sr = float(np.nanvar(sr))
        n_trials = int(ok.sum())
        df = pd.DataFrame({"cell": cell, "sig": idx[:, 0], "sl": idx[:, 1], "tp": idx[:, 2], "filt": idx[:, 3],
                           "n_days": n, "mean_usd": mean, "t": t, "t_smooth": ts, "blocks_pos": pos})
        df["label"] = [sig_lab[a] + " | " + st_lab[b] + " | " + tp_lab[c] + " | " + FILTERS[d]
                       for a, b, c, d in idx]
        df.to_parquet(_paths.WORK + "/disc_configs_%s.parquet" % cell)
        cand = df[(df["blocks_pos"] >= 3) & df["t_smooth"].notna()].sort_values("t_smooth", ascending=False)
        chosen = None
        dsr = float("nan")
        if len(cand) > 0:
            chosen = cand.iloc[0]
            k = int(chosen.name)
            dsr = deflated_sharpe(R[k][MASK[k]], n_trials, var_sr)
        pcell[cell] = p
        cells.append({"cell": cell, "configs_evaluable": n_trials, "t_gt_2_real": real_cnt,
                      "t_gt_2_null_median": float(np.median(cnt)), "t_gt_2_null_p95": float(np.percentile(cnt, 95)),
                      "p": p, "best_t": float(np.nanmax(t)), "best_t_null_median": float(np.median(best)),
                      "best_t_null_p95": float(np.percentile(best, 95)),
                      "share_positive": float(np.mean(mean[ok] > 0)), "median_mean_usd": float(np.median(mean[ok])),
                      "dsr_selected": dsr})
        top3 = cand.head(3)
        for _, r in top3.iterrows():
            tops.append(r.to_dict())
        sel = []
        for _, r in top3.iterrows():
            sel.append({"config_row": int(r.name), "sig": int(r["sig"]), "sl": int(r["sl"]), "tp": int(r["tp"]),
                        "filt": int(r["filt"]), "label": r["label"], "disc_t": float(r["t"]),
                        "disc_t_smooth": float(r["t_smooth"]), "disc_mean_usd": float(r["mean_usd"]),
                        "disc_days": int(r["n_days"])})
        selection["cells"][cell] = {"chosen": sel[0] if sel else None, "top3_info": sel, "dsr": dsr, "p": p}
        print(cell, "t>2:", real_cnt, "null med", np.median(cnt), "p", round(p, 3), "best t", round(np.nanmax(t), 2),
              "dsr", round(dsr, 3), round(time.time() - t0), "s", flush=True)
    adj = bh([pcell[c] for c in CELLS])
    for i, c in enumerate(CELLS):
        cells[i]["p_bh"] = float(adj[i])
        selection["cells"][c]["p_bh"] = float(adj[i])
        passes = adj[i] < 0.05 and selection["cells"][c]["dsr"] >= 0.95
        selection["cells"][c]["passes_discovery"] = bool(passes)
    pd.DataFrame(cells).to_csv(_paths.OUT + "/discovery_cells.csv", index=False)
    pd.DataFrame(tops).to_csv(_paths.OUT + "/discovery_top_configs.csv", index=False)
    with open(_paths.OUT + "/selection.json", "w") as f:
        json.dump(selection, f, indent=1, ensure_ascii=False)
    print(pd.DataFrame(cells).to_string())


if __name__ == "__main__":
    main()
