"""
Step s03: the professor's setting (fixed in advance) and the frozen selection, discovery and validation,
one position at a time.

    results/<MKT>_prof_reference.csv           t 1, x 400 %, k >= 3, react + dwell D1, 120 min, 5 entries x 11 exits,
                                               no filter and ATR <= median
    results/<MKT>_selection.json, results/<MKT>_validation.csv, results/<MKT>_validation_trades.csv
Run:  python s03_validation.py NQ ES
"""
import json
import os
import sys

import numpy as np
import pandas as pd

import _paths  # noqa: F401
import config
from lib import engine as E
from lib import grid as G
from lib import trades as T

PROF = {"t": 1, "x": 4.0, "k": 3, "mode": "react_dwell_D1", "expiry": 120}


def n_days(z, period):
    return len(np.unique(z["day"][G.period_of_days(z["day"]) == period]))


def main():
    pd.set_option("display.width", 250)
    for mkt in sys.argv[1:]:
        pv = config.MARKETS[mkt]["pv"]
        thr = json.load(open(os.path.join(config.OUT, "%s_vol_thresholds.json" % mkt)))
        # professor's setting
        z = G.load(mkt, PROF["t"], PROF["x"])
        rows = []
        for vol in ["none", "atr_q50"]:
            for lv in E.LEVELS:
                for ex in E.EXITS:
                    s = dict(PROF, level=lv, exit=ex[0], vol=vol)
                    for period in [0, 1]:
                        tr = T.trade_list(z, s, thr, period)
                        r = dict(s, period=["discovery", "validation"][period])
                        r.update(T.summary(tr, n_days(z, period), pv))
                        rows.append(r)
        prof = pd.DataFrame(rows)
        prof.to_csv(os.path.join(config.OUT, "%s_prof_reference.csv" % mkt), index=False)
        print(mkt, "professor")
        piv = prof.pivot_table(index=["vol", "level"], columns="period", values="mean_pts",
                               aggfunc=["min", "median", "max"])
        print(piv.round(2).to_string())
        print(prof.groupby(["vol", "period"])["trades"].median())
        # selection
        grid = pd.read_parquet(os.path.join(config.OUT, "%s_discovery_grid.parquet" % mkt))
        cells = pd.read_csv(os.path.join(config.OUT, "%s_discovery_cells.csv" % mkt))
        top = cells.sort_values(["p", "best_t"], ascending=[True, False]).head(3)
        sel = []
        for _, c in top.iterrows():
            g = grid[(grid.t == c["t"]) & (grid.level == c["level"]) & (grid.trades >= 50)]
            b = g.sort_values("tstat", ascending=False).iloc[0].to_dict()
            b["cell_p"] = float(c["p"])
            b["cell_p_bh"] = float(c["p_bh"])
            b["cell_pass_bh"] = bool(c["pass_bh"])
            sel.append(b)
        json.dump({"frozen_at": pd.Timestamp.now(tz="Europe/Brussels").isoformat(timespec="minutes"), "settings": sel},
                  open(os.path.join(config.OUT, "%s_selection.json" % mkt), "w"), indent=1, default=str)
        rows = []
        trades = []
        for i, s in enumerate(sel):
            z = G.load(mkt, int(s["t"]), float(s["x"]))
            for period in [0, 1]:
                tr = T.trade_list(z, s, thr, period)
                r = {k: s[k] for k in ["t", "x", "k", "mode", "expiry", "level", "vol", "exit", "cell_p_bh"]}
                r["period"] = ["discovery", "validation"][period]
                r.update(T.summary(tr, n_days(z, period), pv))
                yrs = tr["fill"].dt.year
                r["by_year"] = "; ".join("%d: %d tr %.2f" % (y, (yrs == y).sum(), tr["pnl_pts"][yrs == y].mean())
                                         for y in sorted(yrs.unique()))
                rows.append(r)
                tr["setting"] = i
                tr["period"] = r["period"]
                trades.append(tr)
        val = pd.DataFrame(rows)
        val.to_csv(os.path.join(config.OUT, "%s_validation.csv" % mkt), index=False)
        pd.concat(trades).to_csv(os.path.join(config.OUT, "%s_validation_trades.csv" % mkt), index=False)
        print(mkt, "selection")
        print(val.drop(columns=["by_year"]).round(2).to_string())
        print(val[["period", "by_year"]].to_string())


if __name__ == "__main__":
    main()
