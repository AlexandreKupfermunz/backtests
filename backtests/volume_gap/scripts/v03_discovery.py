"""
Step v03: the grid in DISCOVERY and the null test (mirror coin per day).

    results/<MKT>_discovery_grid.parquet   every evaluable setting: count, mean, t, baseline mean
    results/<MKT>_discovery_cells.csv      best t per cell (t x entry level), p of the null test, BH
    results/<MKT>_discovery_null.json      global test: number of settings with t > 2, best t
Run:  python v03_discovery.py NQ [draws]
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd

import _paths  # noqa: F401
import config
from lib import grid as GR
from lib import trades as T

MIN_TRADES = 30
SEED = 11


def bh(pvals, q=0.10):
    p = np.asarray(pvals)
    order = np.argsort(p)
    m = len(p)
    adj = np.empty(m)
    prev = 1.0
    for rank in range(m - 1, -1, -1):
        i = order[rank]
        val = min(prev, p[i] * m / (rank + 1))
        adj[i] = val
        prev = val
    return adj, adj <= q


def main():
    mkt = sys.argv[1]
    draws = 200
    if len(sys.argv) > 2:
        draws = int(sys.argv[2])
    t0 = time.time()
    nlev = len(T.LEVELS)
    ncol = len(GR.COLUMNS)
    col_level = np.array([T.LEVELS.index(c[0]) for c in GR.COLUMNS])
    tf_index = {t: i for i, t in enumerate(config.TIMEFRAMES)}
    # discovery days of the market (for the coins)
    all_days = set()
    for (t, n, m, x) in GR.groups():
        ev, _, _, _ = GR.load_group(mkt, t, n, m, x, 0)
        all_days.update(ev["day"].astype(np.int64).tolist())
        break
    all_days = np.array(sorted(all_days))
    rng = np.random.default_rng(SEED)
    flips = rng.random((draws, len(all_days))) < 0.5

    real_best = np.full((len(config.TIMEFRAMES), nlev), -np.inf)
    null_best = np.full((draws, len(config.TIMEFRAMES), nlev), -np.inf)
    real_n_t2 = 0
    null_n_t2 = np.zeros(draws)
    null_best_all = np.full(draws, -np.inf)
    rows = []
    base_idx = np.array([GR.baseline_index(j) for j in range(len(GR.DETECTIONS))])
    for (t, n, m, x) in GR.groups():
        ev, pnl, mir, fill = GR.load_group(mkt, t, n, m, x, 0)
        M = GR.det_masks(ev)
        cnt, mean, tt = GR.aggregate(M, pnl)
        ok = cnt >= MIN_TRADES
        tt_ok = np.where(ok, tt, -np.inf)
        ti = tf_index[t]
        for lv in range(nlev):
            sel = col_level == lv
            real_best[ti, lv] = max(real_best[ti, lv], np.nanmax(tt_ok[:, sel]))
        real_n_t2 += int((tt_ok > 2).sum())
        # table of evaluable settings
        dj, cj = np.nonzero(ok)
        for a, b in zip(dj, cj):
            d = GR.DETECTIONS[a]
            lv, xm, exn = GR.COLUMNS[b]
            rows.append((t, n, m, x, d["vol"], d["thr"], d["poc"], d["imb"], d["atr"], lv, xm, exn,
                         int(cnt[a, b]), float(mean[a, b]), float(tt[a, b]), float(mean[base_idx[a], b]),
                         int(cnt[base_idx[a], b])))
        # null
        day_pos = np.searchsorted(all_days, ev["day"].values.astype(np.int64))
        filled = (~np.isnan(pnl)).astype(np.float32)
        cntn = M @ filled
        okn = cntn >= MIN_TRADES
        p0 = np.nan_to_num(pnl).astype(np.float32)
        m0 = np.nan_to_num(mir).astype(np.float32)
        for k in range(draws):
            fe = flips[k, day_pos][:, None]
            pd_ = np.where(fe, m0, p0)
            s = M @ pd_
            sq = M @ (pd_ * pd_)
            _, _, tn = GR.stats_from(cntn, s, sq)
            tn = np.where(okn, tn, -np.inf)
            for lv in range(nlev):
                sel = col_level == lv
                null_best[k, ti, lv] = max(null_best[k, ti, lv], np.nanmax(tn[:, sel]))
            null_n_t2[k] += (tn > 2).sum()
            null_best_all[k] = max(null_best_all[k], np.nanmax(tn))
        print(GR.group_name(mkt, t, n, m, x), "events", len(ev), "seconds", round(time.time() - t0), flush=True)

    cols = ["t", "n", "m", "x", "vol", "thr", "poc", "imb", "atr", "level", "expiry", "exit", "trades", "mean", "tstat",
            "baseline_mean", "baseline_trades"]
    grid = pd.DataFrame(rows, columns=cols)
    grid.to_parquet(os.path.join(config.OUT, "%s_discovery_grid.parquet" % mkt))
    cells = []
    for ti, t in enumerate(config.TIMEFRAMES):
        for lv in range(nlev):
            p = float(np.mean(null_best[:, ti, lv] >= real_best[ti, lv]))
            g = grid[(grid.t == t) & (grid.level == T.LEVELS[lv])]
            cells.append({"t": t, "level": T.LEVELS[lv], "settings": len(g), "share_positive": float((g["mean"] > 0).mean()),
                          "median_mean": float(g["mean"].median()), "best_t": float(real_best[ti, lv]),
                          "null_best_t_median": float(np.median(null_best[:, ti, lv])), "p": p})
    cells = pd.DataFrame(cells)
    cells["p_bh"], cells["pass_bh"] = bh(cells["p"].values)
    cells.to_csv(os.path.join(config.OUT, "%s_discovery_cells.csv" % mkt), index=False)
    glob = {"evaluable": int(len(grid)), "real_n_t2": int(real_n_t2),
            "null_n_t2_median": float(np.median(null_n_t2)), "null_n_t2_p95": float(np.percentile(null_n_t2, 95)),
            "p_n_t2": float(np.mean(null_n_t2 >= real_n_t2)),
            "real_best_t": float(real_best.max()), "null_best_t_median": float(np.median(null_best_all)),
            "null_best_t_p95": float(np.percentile(null_best_all, 95)),
            "p_best_t": float(np.mean(null_best_all >= real_best.max())), "draws": draws}
    json.dump(glob, open(os.path.join(config.OUT, "%s_discovery_null.json" % mkt), "w"), indent=1)
    print(json.dumps(glob, indent=1))
    print(cells.round(3).to_string())


if __name__ == "__main__":
    main()
