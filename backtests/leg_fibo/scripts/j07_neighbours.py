"""Step j07: neighbours of the only NQ setting that stays positive in validation (written after the results: descriptive)."""
import os

import numpy as np
import pandas as pd

import _paths  # noqa: F401
import config
from lib import engine as E
from lib import grid as GR

rows = []
for market in ["NQ", "ES"]:
    d = GR.load(market)
    meta = d["meta"]
    m = GR.masks(d, "mid")
    full = m["htf"]["ema15"] & m["vp"]["va"] & m["tpo"]["tpoc"]
    cases = []
    for tf in config.TIMEFRAMES:
        for k in config.K_LIST:
            cases.append(("tf%d k%d" % (tf, k), (meta[:, 2] == tf) & (meta[:, 3] == k) & full, "leg_r382"))
    b = (meta[:, 2] == 2) & (meta[:, 3] == 3)
    for ex in E.EXITS:
        cases.append(("exit " + ex, b & full, ex))
    cases.append(("no VA", b & m["htf"]["ema15"] & m["tpo"]["tpoc"], "leg_r382"))
    cases.append(("no TPO", b & m["htf"]["ema15"] & m["vp"]["va"], "leg_r382"))
    cases.append(("no trend", b & m["vp"]["va"] & m["tpo"]["tpoc"], "leg_r382"))
    cases.append(("contre tendance", b & m["vp"]["va"] & m["tpo"]["tpoc"] & (d["htf_conf_ema15"] == -1), "leg_r382"))
    for h in ["ema10", "str10", "str15"]:
        cases.append(("tendance " + h, b & m["htf"][h] & m["vp"]["va"] & m["tpo"]["tpoc"], "leg_r382"))
    cases.append(("long", b & full & (meta[:, 1] == 1), "leg_r382"))
    cases.append(("short", b & full & (meta[:, 1] == -1), "leg_r382"))
    for name, mask, ex in cases:
        x = E.EXITS.index(ex)
        row = {"market": market, "case": name}
        for per, p in [(0, "dec"), (1, "val")]:
            r = np.flatnonzero(mask & (d["period"] == per) & np.isfinite(d["R"][:, 0, x]))
            r = GR.one_position(r, d["t_fill"][:, 0], d["t_exit"][:, 0, x])
            R = d["R"][r, 0, x].astype(float)
            if len(R) < 8:
                continue
            row["n_" + p] = len(R)
            row["R_" + p] = R.mean()
            row["t_" + p] = R.mean() / (R.std(ddof=1) / np.sqrt(len(R)))
            row["gagnants_" + p] = (R > 0).mean()
        rows.append(row)
df = pd.DataFrame(rows)
df.to_csv(os.path.join(config.OUT, "neighbours.csv"), index=False)
print(df.round(2).to_string())
