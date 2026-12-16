"""
Step j06: (a) frozen selection in validation, one position at a time, with the same entry without filter;
          (b) every filter alone on the no-exit test at 70.5 % (all legs) and on the reaction entry -> results/<MKT>_filters_alone.csv
"""
import os
import sys

import numpy as np
import pandas as pd

import _paths  # noqa: F401
import config
from lib import engine as E
from lib import grid as GR


def line(R):
    if len(R) < 5:
        return len(R), np.nan, np.nan
    return len(R), R.mean(), R.mean() / (R.std(ddof=1) / np.sqrt(len(R)))


for market in sys.argv[1:]:
    d = GR.load(market)
    meta = d["meta"]
    sel = pd.read_csv(os.path.join(config.OUT, "%s_selection.csv" % market), keep_default_na=False)
    out = []
    for s in sel.itertuples():
        en = E.ENTRIES.index(s.entry)
        x = E.EXITS.index(s.exit)
        m = GR.masks(d, s.entry)
        base = (meta[:, 2] == s.tf) & (meta[:, 3] == s.k) & np.isfinite(d["R"][:, en, x])
        filt = m["htf"][s.htf] & m["vp"][s.vp] & m["dp"][s.dp] & m["tpo"][s.tpo] & m["of"][s.of]
        for per, pname in [(0, "dec"), (1, "val")]:
            for label, mask in [("selection", base & filt), ("no filter", base)]:
                r = np.flatnonzero(mask & (d["period"] == per))
                r = GR.one_position(r, d["t_fill"][:, en], d["t_exit"][:, en, x])
                n, mean, t = line(d["R"][r, en, x].astype(float))
                out.append([s.tf, s.k, s.entry, s.exit, s.htf, s.vp, s.dp, s.tpo, s.of, pname, label, n, mean, t,
                            d["net"][r, en, x].mean() / 4])
    v = pd.DataFrame(out, columns=["tf", "k", "entry", "exit", "htf", "vp", "dp", "tpo", "of", "periode", "version",
                                   "n", "R", "t", "points"])
    v.to_csv(os.path.join(config.OUT, "%s_validation.csv" % market), index=False)
    print(market)
    print(v.round(2).to_string())
    rows = []
    v705 = 6
    for entry in ["mid", "react"]:
        m = GR.masks(d, entry)
        for fam in m:
            for opt, mask in m[fam].items():
                row = {"base": entry, "filtre": fam + ":" + opt}
                for per, p in [(0, "dec"), (1, "val")]:
                    q = mask & (d["period"] == per)
                    if entry == "mid":
                        y = d["gain"][q, v705].astype(float) * 100
                        name = "gain70_pct"
                    else:
                        y = d["R"][q, 2, E.EXITS.index("leg_high")].astype(float)
                        name = "R_leg_high"
                    n, mean, t = GR.day_t(y, meta[q, 0])
                    row["n_" + p] = n
                    row["moy_" + p] = mean
                    row["t_" + p] = t
                rows.append(row)
    f = pd.DataFrame(rows)
    f.to_csv(os.path.join(config.OUT, "%s_filters_alone.csv" % market), index=False)
    print(f.round(2).to_string())
