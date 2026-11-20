"""
Step p04: validation of the FROZEN selection (results/selection.json). Information only if no cell passed
discovery. Also: what happens in validation to ALL the configs with t > 2 in discovery.

    run: python p04_validation.py
    out: results/validation.csv, results/validation_all_t2.csv
"""
import json

import numpy as np
import pandas as pd

import _paths
from markets import CELLS
from p03_discovery import MIN_N, cell_matrices
from stats import all_t


def stats_of(x):
    n = len(x)
    if n < 2:
        return n, float("nan"), float("nan"), float("nan"), float("nan")
    m = x.mean()
    sd = x.std(ddof=1)
    t = float("nan")
    if sd > 0:
        t = m / sd * np.sqrt(n)
    eq = np.cumsum(x)
    dd = float(np.min(eq - np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]))
    return n, float(m), float(t), float((x > 0).mean()), dd


def main():
    with open(_paths.OUT + "/selection.json") as f:
        sel = json.load(f)
    rows = []
    surv = []
    for cell in CELLS:
        R1, M1, K1, _ = cell_matrices(cell, 1, "val")
        R2, M2, K2, _ = cell_matrices(cell, 2, "val")
        Rd, Md, Kd, _ = cell_matrices(cell, 1, "disc")
        for rank, c in enumerate(sel["cells"][cell]["top3_info"]):
            k = c["config_row"]
            n, m, t, win, dd = stats_of(R1[k][K1[k]])
            n2, m2, t2, win2, dd2 = stats_of(R2[k][K2[k]])
            nd, md, td, wd, ddd = stats_of(Rd[k][Kd[k]])
            verdict = "REJETE"
            if m > 0 and t >= 2 and m2 > 0:
                verdict = "positive (info only, the cell did not pass discovery)"
            rows.append({"cell": cell, "rank": rank + 1, "label": c["label"],
                         "disc_days": nd, "disc_mean_usd": md, "disc_t": td,
                         "val_days": n, "val_mean_usd": m, "val_t": t, "val_win_rate": win, "val_max_dd_usd": dd,
                         "val_mean_usd_slip2": m2, "val_t_slip2": t2, "verdict": verdict})
        td_all, nd_all, md_all = all_t(Rd, Kd, MIN_N)
        tv_all, nv_all, mv_all = all_t(R1, K1, 20)
        good = td_all > 2
        surv.append({"cell": cell, "disc_t_gt_2": int(np.nansum(good)),
                     "val_positive_share": float(np.mean(mv_all[good] > 0)) if good.sum() > 0 else float("nan"),
                     "val_t_gt_2": int(np.nansum(tv_all[good] > 2)),
                     "all_configs_val_positive_share": float(np.mean(mv_all[~np.isnan(tv_all)] > 0))})
    pd.DataFrame(rows).to_csv(_paths.OUT + "/validation.csv", index=False)
    pd.DataFrame(surv).to_csv(_paths.OUT + "/validation_all_t2.csv", index=False)
    pd.set_option("display.width", 250)
    print(pd.DataFrame(rows).drop(columns=["label"]).to_string())
    for r in rows:
        print(r["cell"], r["rank"], r["label"])
    print(pd.DataFrame(surv).to_string())


if __name__ == "__main__":
    main()
