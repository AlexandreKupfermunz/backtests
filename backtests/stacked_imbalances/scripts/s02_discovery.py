"""
Step s02: the grid in DISCOVERY and the null test (one coin per day: real trade or mirror trade).

    results/<MKT>_vol_thresholds.json     percentiles of the volatility measures (discovery)
    results/<MKT>_discovery_grid.parquet  every evaluable setting: trades, mean (points), t
    results/<MKT>_discovery_cells.csv     best t per cell (t x entry), p of the null test, BH
    results/<MKT>_discovery_null.json     global test
Run:  python s02_discovery.py NQ [draws]
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd

import _paths  # noqa: F401
import config
from lib import engine as E
from lib import grid as G

MIN_TRADES = 30
SEED = 7


def bh(p, q=0.10):
    p = np.asarray(p)
    order = np.argsort(p)
    m = len(p)
    adj = np.empty(m)
    prev = 1.0
    for rank in range(m - 1, -1, -1):
        i = order[rank]
        prev = min(prev, p[i] * m / (rank + 1))
        adj[i] = prev
    return adj, adj <= q


def main():
    mkt = sys.argv[1]
    draws = 200
    if len(sys.argv) > 2:
        draws = int(sys.argv[2])
    t0 = time.time()
    thr = G.vol_thresholds(mkt)
    json.dump(thr, open(os.path.join(config.OUT, "%s_vol_thresholds.json" % mkt), "w"), indent=1)
    # discovery days
    days = set()
    for t in config.TIMEFRAMES:
        z = G.load(mkt, t, config.RATIOS[0])
        days.update(z["day"][G.period_of_days(z["day"]) == 0].tolist())
    days = np.array(sorted(days))
    rng = np.random.default_rng(SEED)
    flips = (rng.random((draws, len(days))) < 0.5).astype(np.float64)
    level_of = np.broadcast_to(np.arange(G.NL)[None, None, None, :, None, None], G.SHAPE).reshape(-1)
    real_best = np.full((len(config.TIMEFRAMES), G.NL), -np.inf)
    null_best = np.full((draws, len(config.TIMEFRAMES), G.NL), -np.inf)
    real_n2 = 0
    null_n2 = np.zeros(draws)
    null_best_all = np.full(draws, -np.inf)
    frames = []
    for ti, t in enumerate(config.TIMEFRAMES):
        for x in config.RATIOS:
            z = G.load(mkt, t, x)
            sel = G.period_of_days(z["day"]) == 0
            cnt, s, q, ms, mq = G.day_sums(z, sel, thr, days)
            C = cnt.sum(0)
            mean, tt = G.tstat(C, s.sum(0), q.sum(0))
            ok = C >= MIN_TRADES
            tt_ok = np.where(ok, tt, -np.inf)
            real_n2 += int((tt_ok > 2).sum())
            for lv in range(G.NL):
                real_best[ti, lv] = max(real_best[ti, lv], tt_ok[level_of == lv].max())
            # null
            S_null = flips @ ms + (1 - flips) @ s
            Q_null = flips @ mq + (1 - flips) @ q
            _, tn = G.tstat(C[None, :], S_null, Q_null)
            tn = np.where(ok[None, :], tn, -np.inf)
            null_n2 += (tn > 2).sum(1)
            null_best_all = np.maximum(null_best_all, tn.max(1))
            for lv in range(G.NL):
                null_best[:, ti, lv] = np.maximum(null_best[:, ti, lv], tn[:, level_of == lv].max(1))
            # table
            idx = np.flatnonzero(ok)
            ik, im, ix, il, iv, ie = np.unravel_index(idx, G.SHAPE)
            frames.append(pd.DataFrame({
                "t": t, "x": x, "k": np.array(config.STACK_MIN)[ik], "mode": np.array(E.MODES)[im],
                "expiry": np.array(config.EXPIRIES)[ix], "level": np.array(E.LEVELS)[il],
                "vol": np.array(G.VOL_FILTERS)[iv], "exit": np.array([e[0] for e in E.EXITS])[ie],
                "trades": C[idx].astype(int), "mean": mean[idx], "tstat": tt[idx],
                "mirror_mean": ms.sum(0)[idx] / C[idx]}))
            print(mkt, "t", t, "x", x, "stacks", int(sel.sum()), round(time.time() - t0), "s", flush=True)
    grid = pd.concat(frames, ignore_index=True)
    grid.to_parquet(os.path.join(config.OUT, "%s_discovery_grid.parquet" % mkt))
    cells = []
    for ti, t in enumerate(config.TIMEFRAMES):
        for lv in range(G.NL):
            g = grid[(grid.t == t) & (grid.level == E.LEVELS[lv])]
            cells.append({"t": t, "level": E.LEVELS[lv], "settings": len(g),
                          "share_positive": float((g["mean"] > 0).mean()), "median_mean": float(g["mean"].median()),
                          "best_t": float(real_best[ti, lv]),
                          "null_best_t_median": float(np.median(null_best[:, ti, lv])),
                          "p": float(np.mean(null_best[:, ti, lv] >= real_best[ti, lv]))})
    cells = pd.DataFrame(cells)
    cells["p_bh"], cells["pass_bh"] = bh(cells["p"].values)
    cells.to_csv(os.path.join(config.OUT, "%s_discovery_cells.csv" % mkt), index=False)
    glob = {"evaluable": int(len(grid)), "share_positive": float((grid["mean"] > 0).mean()),
            "median_mean": float(grid["mean"].median()),
            "real_n_t2": real_n2, "null_n_t2_median": float(np.median(null_n2)),
            "null_n_t2_p95": float(np.percentile(null_n2, 95)), "p_n_t2": float(np.mean(null_n2 >= real_n2)),
            "real_best_t": float(real_best.max()), "null_best_t_median": float(np.median(null_best_all)),
            "p_best_t": float(np.mean(null_best_all >= real_best.max())), "draws": draws,
            "mirror_beats_real_share": float((grid["mirror_mean"] > grid["mean"]).mean())}
    json.dump(glob, open(os.path.join(config.OUT, "%s_discovery_null.json" % mkt), "w"), indent=1)
    print(json.dumps(glob, indent=1))
    pd.set_option("display.width", 200)
    print(cells.round(3).to_string())


if __name__ == "__main__":
    main()
