# r05: results of the walk-forward (discovery).
import sys
import json
import numpy as np
import pandas as pd
import _paths  # noqa: F401  (vwap_regimes/ on sys.path and as working folder)
from lib.evaluate import compare, economic

K = 0.5
p = pd.read_pickle("data_cache/r04_preds.pkl").reset_index(drop=True)
d = pd.read_pickle("data_cache/dataset.pkl")
d = d[d["period"] == "discovery"]

res = {}
lgb_cmp = compare(p, "ll_")
log_cmp = compare(p, "lllog_")
lgb_cmp.to_csv("results/r05_nested_lgb.csv", index=False)
log_cmp.to_csv("results/r05_nested_logit.csv", index=False)

# decomposition: 'range or not' and 'direction if trend'
dec = []
for name in ["M0", "M1", "M2", "M3a", "M3b", "M3"]:
    pr = np.clip(p["p1_" + name], 1e-12, 1 - 1e-12)
    is_range = (p["y"] == 1).astype(float)
    ll_range = -(is_range * np.log(pr) + (1 - is_range) * np.log(1 - pr))
    tr = p["y"] != 1
    pb = np.clip(p.loc[tr, "p2_" + name] / (p.loc[tr, "p2_" + name] + p.loc[tr, "p0_" + name]), 1e-12, 1 - 1e-12)
    isbull = (p.loc[tr, "y"] == 2).astype(float)
    ll_dir = -(isbull * np.log(pb) + (1 - isbull) * np.log(1 - pb))
    dec.append({"model": name, "ll_range_vs_trend": float(ll_range.mean()),
                "ll_direction_given_trend": float(ll_dir.mean())})
    p["llr_" + name] = ll_range
    p.loc[tr, "lld_" + name] = ll_dir
dec = pd.DataFrame(dec)
dec.to_csv("results/r05_decomposition.csv", index=False)

# t-tests on the two sub-problems
sub = []
for a, b in [("M0", "M1"), ("M1", "M2"), ("M2", "M3a"), ("M2", "M3b"), ("M0", "M3")]:
    for kind in ["llr_", "lld_"]:
        g = (p[kind + a] - p[kind + b]).dropna()
        per_day = g.groupby(p.loc[g.index, "day"]).mean()
        per_block = g.groupby(p.loc[g.index, "block"]).mean()
        sub.append({"part": "range_vs_trend" if kind == "llr_" else "direction",
                    "from": a, "to": b, "gain": float(g.mean()),
                    "t_days": float(per_day.mean() / per_day.std() * np.sqrt(len(per_day))),
                    "blocks_positive": int((per_block > 0).sum())})
sub = pd.DataFrame(sub)
sub.to_csv("results/r05_subproblems.csv", index=False)

eco = pd.DataFrame([economic(p, d, K, m) for m in ["M0", "M1", "M2", "M3"]])
eco.to_csv("results/r05_economic.csv", index=False)

prior_ll = p["ll_prior"].mean()
pd.set_option("display.width", 200)
print("log-loss prior", round(prior_ll, 5))
print(p[[c for c in p.columns if c.startswith("ll_")]].mean().round(5).to_string())
print(p[[c for c in p.columns if c.startswith("lllog_")]].mean().round(5).to_string())
print(lgb_cmp.round(5).to_string())
print(log_cmp.round(5).to_string())
print(dec.round(5).to_string())
print(sub.round(5).to_string())
print(eco.round(3).to_string())
