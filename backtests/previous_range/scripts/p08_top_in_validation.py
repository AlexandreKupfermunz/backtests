"""
Step p08 (information): what do ALL the configs with t > 2 in discovery do in validation ?

A real effect should keep most of them positive. Pure luck gives about half or less.
Output: results/top_configs_validation.csv (one line per config) and a summary per cell on screen.
"""
import os

import numpy as np
import pandas as pd

import _paths
import signals as sg
from engine import exit_table
from p04_grid import GRID_DIR, MIN_TRADES


def main():
    table = pd.read_csv(os.path.join(_paths.OUT, "signal_table.csv"), index_col="sig")
    labels = [r[4] for r in exit_table()]
    rows = []
    for asset in sg.SEARCH_ASSETS:
        ev = pd.read_parquet(os.path.join(_paths.WORK, "events_%s.parquet" % asset))
        z = np.load(os.path.join(_paths.WORK, "outcomes_%s_val.npz" % asset))
        ev_v = ev.loc[z["ev"]].reset_index()
        pnl_v = z["pnl"]
        for session in sg.SESSIONS:
            g = np.load(os.path.join(GRID_DIR, "grid_%s_%s.npz" % (asset, session)))
            ok = (g["n"] >= MIN_TRADES) & (g["t"] > 2)
            for k, slot in zip(*np.nonzero(ok)):
                sig = int(g["sig"][k])
                row = table.loc[sig]
                mem = sg.members(ev_v, row)
                p = pnl_v[mem, 0, slot].astype(np.float64)
                p = p[np.isfinite(p)]
                r = {"cell": row["cell"], "sig": sig, "exit": labels[slot], "disc_n": int(g["n"][k, slot]),
                     "disc_mean_ticks": float(g["mean"][k, slot]), "disc_t": float(g["t"][k, slot]),
                     "val_n": len(p), "val_mean_ticks": float(p.mean()) if len(p) else np.nan}
                if len(p) > 1:
                    r["val_t"] = float(p.mean() / p.std(ddof=1) * np.sqrt(len(p)))
                rows.append(r)
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(_paths.OUT, "top_configs_validation.csv"), index=False, float_format="%.4f")
    summ = res.groupby("cell").agg(configs=("sig", "size"), val_share_positive=("val_mean_ticks", lambda x: (x > 0).mean()),
                                   val_median_ticks=("val_mean_ticks", "median"),
                                   val_share_t_above_2=("val_t", lambda x: (x > 2).mean()))
    print(summ.round(3).to_string())
    print("all: configs %d | positive in validation %.3f | t > 2 in validation %.3f" % (
        len(res), (res["val_mean_ticks"] > 0).mean(), (res["val_t"] > 2).mean()))


if __name__ == "__main__":
    main()
