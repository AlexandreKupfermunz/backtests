"""Step j03: test without any exit rule (see preregistration, step_1) -> results/<MKT>_no_exit.csv"""
import os
import sys

import numpy as np
import pandas as pd

import _paths  # noqa: F401
import config
from lib import grid as GR
from j01_build import LEVELS

for market in sys.argv[1:]:
    d = GR.load(market)
    day = d["meta"][:, 0]
    e = d["ev"]
    poc = e[:, 6]
    trend = d["htf_conf_ema15"]
    out = []
    for per, pname in [(0, "discovery"), (1, "validation")]:
        base = d["period"] == per
        for v, r in enumerate(LEVELS):
            groups = {"all": base, "with ema15 trend": base & (trend == 1), "against ema15": base & (trend == -1),
                      "tendance str15": base & (d["htf_conf_str15"] == 1),
                      "POC within +-5 of the level": base & (np.abs(poc - r) <= 0.05),
                      "POC loin (>20)": base & (np.abs(poc - r) > 0.20),
                      "tendance + POC +-5": base & (trend == 1) & (np.abs(poc - r) <= 0.05),
                      "long": base & (d["meta"][:, 1] == 1), "short": base & (d["meta"][:, 1] == -1)}
            for g, sel in groups.items():
                n, mean, t = GR.day_t(d["gain"][sel, v], day[sel])
                w = d["won"][sel, v]
                w = w[np.isfinite(w)]
                w = w[w >= 0]
                out.append({"period": pname, "level": r, "group": g, "n": n, "gain_S": mean, "t": t,
                            "P_high": w.mean(), "chance": 1 - r})
    df = pd.DataFrame(out)
    df.to_csv(os.path.join(config.OUT, "%s_no_exit.csv" % market), index=False)
    print(market)
    for per in ["discovery", "validation"]:
        x = df[df.periode == per]
        print(per, "gain (% of the leg) | t | P(high first)-chance (pts)")
        for c, f in [("gain_S", 100), ("t", 1)]:
            print((x.pivot(index="group", columns="level", values=c) * f).round(1).to_string())
        x = x.assign(e=100 * (x.P_high - x.chance))
        print(x.pivot(index="group", columns="level", values="e").round(1).to_string())
        print(x.pivot(index="group", columns="level", values="n").to_string())
