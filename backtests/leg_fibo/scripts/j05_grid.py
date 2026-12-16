"""Step j05: the grid in discovery, luck test, filters, frozen selection, then validation."""
import json
import os
import sys
import time

import numpy as np
import pandas as pd

import _paths  # noqa: F401
import config
from lib import engine as E
from lib import grid as GR

MIN_N = 40
DRAWS = 500


def bh(p):
    p = np.asarray(p)
    order = np.argsort(p)
    adj = np.empty(len(p))
    prev = 1.0
    for k in range(len(p) - 1, -1, -1):
        prev = min(prev, p[order[k]] * len(p) / (k + 1))
        adj[order[k]] = prev
    return adj


def main(market):
    t0 = time.time()
    d = GR.load(market)
    meta = d["meta"]
    all_days = d["days"]
    coins = np.random.default_rng(16).random((DRAWS, len(all_days))) < 0.5
    cells = []
    table = []
    null_count = np.zeros(DRAWS)
    null_best = np.full(DRAWS, -9.0)
    real_count = 0
    for tf in config.TIMEFRAMES:
        for en, entry in enumerate(E.ENTRIES):
            m = GR.masks(d, entry)
            sets = GR.settings(m)
            best = -9.0
            cell_null = np.full(DRAWS, -9.0)
            for k in config.K_LIST:
                traded = np.isfinite(d["R"][:, en, :]).any(1) & (meta[:, 2] == tf) & (meta[:, 3] == k)
                r0 = np.flatnonzero(traded & (d["period"] == 0))
                r1 = np.flatnonzero(traded & (d["period"] == 1))
                W0 = GR.matrix(m, r0, sets)
                # identical settings (same trades) are kept once for the luck test
                enough = W0.sum(1) >= MIN_N
                _, uniq = np.unique(np.packbits(W0 > 0, axis=1), axis=0, return_index=True)
                use = np.zeros(len(sets), bool)
                use[uniq] = True
                n, mean, t = GR.stats(W0, d["R"][r0, en])
                n1, mean1, t1 = GR.stats(GR.matrix(m, r1, sets), d["R"][r1, en])
                ok = (n >= MIN_N)
                i, x = np.nonzero(ok)
                table.append(pd.DataFrame({"tf": tf, "k": k, "entry": entry, "set": i, "exit": x, "uniq": use[i],
                                           "n": n[i, x], "R": mean[i, x], "t": t[i, x], "n_val": n1[i, x],
                                           "R_val": mean1[i, x], "t_val": t1[i, x]}))
                keep = enough & use
                if not keep.any():
                    continue
                tt = np.where(ok, t, -9.0)[keep]
                best = max(best, tt.max())
                real_count += int((tt > 2).sum())
                di = np.searchsorted(all_days, meta[r0, 0])
                Wk = W0[keep]
                R0 = d["R"][r0, en]
                M0 = d["Rm"][r0, en]
                for c in range(DRAWS):
                    Y = np.where(coins[c][di][:, None], M0, R0)
                    nn, _, tn = GR.stats(Wk, Y)
                    tn = np.where(nn >= MIN_N, tn, -9.0)
                    cell_null[c] = max(cell_null[c], tn.max())
                    null_count[c] += (tn > 2).sum()
            cells.append({"tf": tf, "entry": entry, "best_t": best, "null_med": np.median(cell_null),
                          "p": (1 + (cell_null >= best).sum()) / (DRAWS + 1)})
            null_best = np.maximum(null_best, cell_null)
            print(cells[-1], round(time.time() - t0), "s", flush=True)
    cells = pd.DataFrame(cells)
    cells["p_bh"] = bh(cells["p"])
    cells.to_csv(os.path.join(config.OUT, "%s_cells.csv" % market), index=False)
    g = pd.concat(table, ignore_index=True)
    names = {en: GR.settings(GR.masks(d, en)) for en in E.ENTRIES}
    for f, fam in enumerate(["htf", "vp", "dp", "tpo", "of"]):
        g[fam] = [names[a][b][f] for a, b in zip(g["entry"], g["set"])]
    g["exit"] = np.array(E.EXITS)[g["exit"]]
    g.drop(columns="set").to_parquet(os.path.join(config.OUT, "%s_grid.parquet" % market))
    u = g[g.uniq]
    info = {"settings": int(len(g)), "unique": int(len(u)), "positive": float((u.R > 0).mean()),
            "median_R": float(u.R.median()), "t_above_2": real_count, "null_t_above_2_median": float(np.median(null_count)),
            "p_count": float((1 + (null_count >= real_count).sum()) / (DRAWS + 1)), "best_t": float(cells.best_t.max()),
            "null_best_median": float(np.median(null_best)),
            "p_best": float((1 + (null_best >= cells.best_t.max()).sum()) / (DRAWS + 1)),
            "positive_val_all": float((u.R_val > 0).mean()), "positive_val_of_t2": float((u[u.t > 2].R_val > 0).mean()),
            "median_R_val_of_t2": float(u[u.t > 2].R_val.median())}
    json.dump(info, open(os.path.join(config.OUT, "%s_grid.json" % market), "w"), indent=1)
    print(json.dumps(info, indent=1))
    print(cells.round(3).to_string())
    # each filter against the same setting without it
    rows = []
    key = ["tf", "k", "entry", "exit", "htf", "vp", "dp", "tpo", "of"]
    for fam in ["htf", "vp", "dp", "tpo", "of"]:
        other = [c for c in key if c != fam]
        none = g[g[fam] == "none"][other + ["R", "R_val"]]
        for opt in g[fam].unique():
            if opt == "none":
                continue
            x = g[g[fam] == opt].merge(none, on=other, suffixes=("", "_0"))
            v = x[x.n_val >= 20]
            rows.append({"famille": fam, "filtre": opt, "paires": len(x), "mieux_dec": (x.R > x.R_0).mean(),
                         "delta_R_dec": (x.R - x.R_0).median(), "mieux_val": (v.R_val > v.R_val_0).mean(),
                         "delta_R_val": (v.R_val - v.R_val_0).median()})
    f = pd.DataFrame(rows)
    f.to_csv(os.path.join(config.OUT, "%s_filters.csv" % market), index=False)
    print(f.round(3).to_string())
    # frozen selection
    top = cells.sort_values("p").head(3)
    sel = []
    for c in top.itertuples():
        x = g[(g.tf == c.tf) & (g.entry == c.entry) & (g.n >= 60)].sort_values("t", ascending=False).head(1)
        sel.append(x)
    sel = pd.concat(sel)
    sel.to_csv(os.path.join(config.OUT, "%s_selection.csv" % market), index=False)
    print(sel.drop(columns=["uniq", "set"]).round(2).to_string())


if __name__ == "__main__":
    main(sys.argv[1])
