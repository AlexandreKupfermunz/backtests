"""Step j04: Alexandre's own setting, fixed in advance, both periods, one position at a time."""
import os
import sys

import numpy as np
import pandas as pd

import _paths  # noqa: F401
import config
from lib import engine as E
from lib import grid as GR

for market in sys.argv[1:]:
    d = GR.load(market)
    meta = d["meta"]
    m = GR.masks(d, "react")
    base = (meta[:, 2] == 1) & (meta[:, 3] == 3)
    versions = {"reference (near + ema15)": m["vp"]["near"] & m["htf"]["ema15"],
                "fibo seul + ema15": m["htf"]["ema15"], "fibo seul": m["htf"]["none"],
                "against the trend + near": m["vp"]["near"] & (d["htf_react_ema15"] == -1)}
    rows = []
    for name, sel in versions.items():
        for per, pname in [(0, "dec"), (1, "val")]:
            for x, ex in enumerate(E.EXITS):
                r = np.flatnonzero(base & sel & (d["period"] == per) & np.isfinite(d["R"][:, 2, x]))
                r = GR.one_position(r, d["t_fill"][:, 2], d["t_exit"][:, 2, x])
                R = d["R"][r, 2, x]
                rows.append({"version": name, "periode": pname, "sortie": ex, "n": len(r), "R": R.mean(),
                             "t": R.mean() / (R.std(ddof=1) / np.sqrt(len(r))), "gagnants": (R > 0).mean(),
                             "points": d["net"][r, 2, x].mean() / 4, "R_miroir": d["Rm"][r, 2, x].mean()})
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(config.OUT, "%s_reference.csv" % market), index=False)
    print(market, "reference, 21 sorties")
    a = df[df.version == "reference (near + ema15)"]
    print(a[a.periode == "dec"].drop(columns=["version", "periode"]).merge(
        a[a.periode == "val"].drop(columns=["version", "periode"]), on="sortie", suffixes=("_dec", "_val")).round(2).to_string())
    print(df[df.sortie == "leg_high"].round(3).to_string())
    print(df.groupby(["version", "periode"]).agg(R_med=("R", "median"), R_max=("R", "max"), pos=("R", lambda s: (s > 0).mean())).round(3))
