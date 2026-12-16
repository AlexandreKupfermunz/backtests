"""Step j12: the 12 frozen settings of round 2 -> results/round2_<MKT>.csv, round2_no_exit_<MKT>.csv, round2_luck.json"""
import json
import os
import sys

import numpy as np
import pandas as pd

import _paths  # noqa: F401
import config
from lib import engine as E
from lib import grid as GR
from lib import round2 as R2

SETTINGS = [(1, 3, "mid", "cover3"), (1, 2, "mid", "two3"), (2, 2, "mid", "cover3"), (1, 2, "react", "cover3")]
MAIN = E.EXITS.index("leg_high")


def summary(R):
    if len(R) < 5:
        return len(R), np.nan, np.nan
    return len(R), R.mean(), R.mean() / (R.std(ddof=1) / np.sqrt(len(R)))


luck = {}
for market in sys.argv[1:]:
    d = R2.load(market)
    meta = d["meta"]
    rows = []
    best = -9.0
    null = np.full(2000, -9.0)
    coins = np.random.default_rng(12).random((2000, len(d["days"]))) < 0.5
    for tf, k, entry, area in SETTINGS:
        en = {"mid": 0, "react": 2}[entry]
        for trend in ["30m", "1h", "4h"]:
            row = {"tf": tf, "k": k, "entry": entry, "area": area, "trend": trend}
            for per, p in [(0, "dec"), (1, "val")]:
                ndays = len(np.unique(meta[d["period"] == per, 0]))
                r = R2.rows_of(d, tf, k, area, trend, entry, MAIN, per)
                R = d["R"][r, en, MAIN].astype(float)
                row["jour_" + p] = len(r) / ndays
                row["n_" + p], row["R_" + p], row["t_" + p] = summary(R)
                row["gagn_" + p] = (R > 0).mean()
                row["pts_" + p] = d["net"][r, en, MAIN].mean() / 4
                for name in ["leg_r382", "leg_2R"]:
                    x = E.EXITS.index(name)
                    q = R2.rows_of(d, tf, k, area, trend, entry, x, per)
                    row[name + "_" + p] = d["R"][q, en, x].mean()
                q = R2.rows_of(d, tf, k, "none", trend, entry, MAIN, per)
                row["no_filter_" + p] = d["R"][q, en, MAIN].mean()
                ok = np.isfinite(d["R"][:, en, MAIN]) & (meta[:, 2] == tf) & (meta[:, 3] == k) & (d["period"] == per)
                ok &= R2.trend_mask(d, trend, entry) & ~R2.area_mask(d, area)
                q = GR.one_position(np.flatnonzero(ok), d["t_fill"][:, en], d["t_exit"][:, en, MAIN])
                row["zone_vide_" + p] = d["R"][q, en, MAIN].mean()
                row["n_empty_" + p] = len(q)
                if per == 0:
                    best = max(best, row["t_dec"])
                    di = np.searchsorted(d["days"], meta[r, 0])
                    Y = np.where(coins[:, di], d["Rm"][r, en, MAIN], d["R"][r, en, MAIN]).astype(float)
                    tt = Y.mean(1) / (Y.std(1, ddof=1) / np.sqrt(len(r)))
                    null = np.maximum(null, tt)
            rows.append(row)
    f = pd.DataFrame(rows)
    f.to_csv(os.path.join(config.OUT, "round2_%s.csv" % market), index=False)
    print(market)
    print(f.iloc[:, :17].round(2).to_string())
    print(f[["tf", "k", "entry", "trend"] + [c for c in f.columns if c.startswith(("leg_", "no_filter", "zone", "n_empty"))]].round(2).to_string())
    luck[market] = {"best_t": float(best), "null_median": float(np.median(null)), "p": float((1 + (null >= best).sum()) / 2001)}
    print(luck[market])
    # test without any exit, all legs of 1 and 2 minutes, touch of 70.5 %
    out = []
    for trend in R2.TRENDS:
        for area in R2.AREAS + ["vide"]:
            if area == "vide":
                a = ~R2.area_mask(d, "cover3") & np.isfinite(d["cover"][:, 2])
            else:
                a = R2.area_mask(d, area)
            row = {"trend": trend, "area": area}
            for per, p in [(0, "dec"), (1, "val")]:
                s = a & R2.trend_mask(d, trend, "mid") & (d["period"] == per) & (meta[:, 2] <= 2)
                row["n_" + p], m, row["t_" + p] = GR.day_t(d["gain"][s, 6].astype(float), meta[s, 0])
                row["gain_" + p] = 100 * m
                w = d["won"][s, 6]
                row["P_haut_" + p] = 100 * w[w >= 0].mean()
            out.append(row)
    g = pd.DataFrame(out)
    g.to_csv(os.path.join(config.OUT, "round2_no_exit_%s.csv" % market), index=False)
    print(g.round(1).to_string())
json.dump(luck, open(os.path.join(config.OUT, "round2_luck.json"), "w"), indent=1)
