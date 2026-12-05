# r07: in validation, does the gain of M2 come from 'range or trend' or from the direction?
import numpy as np
import pandas as pd

import _paths  # noqa: F401  (vwap_regimes/ on sys.path and as working folder)
p = pd.read_pickle("data_cache/r06_preds.pkl").reset_index(drop=True)
rows = []
for name in ["M0", "M1", "M2", "M3a", "M3b", "M3"]:
    pr = np.clip(p["p1_" + name], 1e-12, 1 - 1e-12)
    isr = (p["y"] == 1).astype(float)
    p["llr_" + name] = -(isr * np.log(pr) + (1 - isr) * np.log(1 - pr))
    tr = p["y"] != 1
    pb = np.clip(p.loc[tr, "p2_" + name] / (p.loc[tr, "p2_" + name] + p.loc[tr, "p0_" + name]), 1e-12, 1 - 1e-12)
    isb = (p.loc[tr, "y"] == 2).astype(float)
    p.loc[tr, "lld_" + name] = -(isb * np.log(pb) + (1 - isb) * np.log(1 - pb))
for a, b in [("M0", "M1"), ("M1", "M2"), ("M2", "M3a"), ("M2", "M3b"), ("M0", "M3")]:
    for kind in ["llr_", "lld_"]:
        g = (p[kind + a] - p[kind + b]).dropna()
        per_day = g.groupby(p.loc[g.index, "day"]).mean()
        rows.append({"part": "range_vs_trend" if kind == "llr_" else "direction", "from": a, "to": b,
                     "gain": float(g.mean()), "t_days": float(per_day.mean() / per_day.std() * np.sqrt(len(per_day)))})
out = pd.DataFrame(rows)
out.to_csv("results/r07_validation_subproblems.csv", index=False)
print(out.round(5).to_string())
