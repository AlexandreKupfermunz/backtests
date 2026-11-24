"""
Step v05: selection frozen on DISCOVERY, then validation (one position at a time).

Selection (preregistration): the 3 cells (t x entry level) with the lowest p ; in each, the setting with the best t
among those with at least 50 discovery trades. Compared with the baseline (impulse only, same trading rule).
Also: how often does a footprint filter beat 'impulse only' in discovery?

    results/<MKT>_selection.json, results/<MKT>_validation.csv, results/<MKT>_filters_vs_baseline.csv
Run:  python v05_validation.py NQ ES
"""
import json
import os
import sys

import numpy as np
import pandas as pd

import _paths  # noqa: F401
import config
from lib import bars as B
from lib import gaps as G
from lib import grid as GR
from lib import report as R
from lib import trades as T

PTS = {"NQ": 1.0, "ES": 0.25}


def filters_vs_baseline(grid):
    g = grid.copy()
    g["beats"] = g["mean"] > g["baseline_mean"]
    out = []
    for col in ["vol", "poc", "imb"]:
        for val, sub in g.groupby(g[col].astype(str)):
            out.append({"filter": col, "option": val, "settings": len(sub), "share_beats_baseline": sub["beats"].mean(),
                        "median_mean": sub["mean"].median(), "median_baseline": sub["baseline_mean"].median(),
                        "share_positive": (sub["mean"] > 0).mean()})
    return pd.DataFrame(out)


def run_setting(mkt, s, period, bars):
    tick = config.MARKETS[mkt][1]
    comm = config.MARKETS[mkt][4]
    name = GR.group_name(mkt, int(s["t"]), int(s["n"]), int(s["m"]), float(s["x"]))
    ev = pd.read_parquet(os.path.join(config.WORK, "events_%s.parquet" % name))
    per = B.period_of_days(ev["day"].values.astype(np.int64))
    n_days = len(np.unique(ev["day"].values[per == period]))
    poc = s["poc"]
    if poc is None or (isinstance(poc, float) and np.isnan(poc)):
        poc = None
    res = {}
    for who in ["setting", "baseline"]:
        if who == "setting":
            mask = G.is_gap(ev, s["vol"], s["thr"], poc, s["imb"]) & (ev["rng_atr"].values >= s["atr"])
        else:
            mask = ev["rng_atr"].values >= s["atr"]
        e = ev[mask & (per == period)].reset_index(drop=True)
        pnl, mir, fill, ext = T.simulate(bars, e, PTS[mkt], tick, return_exit_ts=True)
        li = T.LEVELS.index(s["level"])
        xi = T.EXPIRIES.index(int(s["expiry"]))
        ei = [x[0] for x in T.EXITS].index(s["exit"])
        pp = pnl[:, li, xi, ei] * tick - comm
        keep = R.one_at_a_time(fill[:, li, xi], ext[:, li, xi, ei], pp)
        res[who] = R.summary(pp[keep], n_days, config.MARKETS[mkt][3])
        if who == "setting":
            res["years"] = {}
            yrs = pd.to_datetime(e["start"].values[keep]).year
            for y in np.unique(yrs):
                res["years"][int(y)] = R.summary(pp[keep][yrs == y])
    return res


def main():
    for mkt in sys.argv[1:]:
        grid = pd.read_parquet(os.path.join(config.OUT, "%s_discovery_grid.parquet" % mkt))
        cells = pd.read_csv(os.path.join(config.OUT, "%s_discovery_cells.csv" % mkt))
        fvb = filters_vs_baseline(grid)
        fvb.to_csv(os.path.join(config.OUT, "%s_filters_vs_baseline.csv" % mkt), index=False)
        top = cells.sort_values(["p", "best_t"], ascending=[True, False]).head(3)
        sel = []
        for _, c in top.iterrows():
            g = grid[(grid.t == c["t"]) & (grid.level == c["level"]) & (grid.trades >= 50)]
            best = g.sort_values("tstat", ascending=False).iloc[0].to_dict()
            best["cell_p"] = float(c["p"])
            best["cell_p_bh"] = float(c["p_bh"])
            sel.append(best)
        json.dump({"frozen_at": pd.Timestamp.now(tz="Europe/Brussels").isoformat(timespec="minutes"),
                   "settings": sel}, open(os.path.join(config.OUT, "%s_selection.json" % mkt), "w"), indent=1,
                  default=str)
        bars = dict(np.load(os.path.join(config.WORK, "bars_%s.npz" % mkt)))
        rows = []
        for s in sel:
            for period in [0, 1]:
                r = run_setting(mkt, s, period, bars)
                row = {k: s[k] for k in ["t", "n", "m", "x", "vol", "thr", "poc", "imb", "atr", "level", "expiry",
                                         "exit", "cell_p_bh"]}
                row["period"] = ["discovery", "validation"][period]
                for k, v in r["setting"].items():
                    if k == "t":
                        row["tstat"] = v
                    else:
                        row[k] = v
                row["baseline_mean"] = r["baseline"].get("mean_pts", np.nan)
                row["baseline_trades"] = r["baseline"].get("trades", 0)
                row["by_year"] = "; ".join("%d: %d tr %.2f" % (y, v["trades"], v.get("mean_pts", np.nan))
                                           for y, v in r["years"].items())
                rows.append(row)
        val = pd.DataFrame(rows)
        val.to_csv(os.path.join(config.OUT, "%s_validation.csv" % mkt), index=False)
        pd.set_option("display.width", 250)
        print(mkt)
        print(fvb.round(3).to_string())
        print(val.drop(columns=["by_year"]).round(2).to_string())
        print(val[["period", "by_year"]].to_string())


if __name__ == "__main__":
    main()
