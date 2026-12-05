# r06: one-shot validation. Training on the whole discovery period
# (minus 1 embargo day), test on the validation period. Hold-out never used.
import sys
import numpy as np
import pandas as pd
import _paths  # noqa: F401  (vwap_regimes/ on sys.path and as working folder)
from lib.features import feature_groups
from lib.models import fit_predict_lgb, fit_predict_logit, logloss_rows
from lib.evaluate import compare, economic

K = "0.5"
d = pd.read_pickle("data_cache/dataset.pkl")
d = d[d["lab_" + K] >= 0]
disc = d[d["period"] == "discovery"]
val = d[d["period"] == "validation"].reset_index(drop=True)
last_day = disc["day"].max()
disc = disc[disc["day"] < last_day]
sets = feature_groups(d.columns)
ytr = disc["lab_" + K].to_numpy().astype(int)
yte = val["lab_" + K].to_numpy().astype(int)
out = pd.DataFrame({"day": val["day"], "m": val["m"], "y": yte})
prior = np.bincount(ytr, minlength=3) / len(ytr)
out["ll_prior"] = logloss_rows(np.tile(prior, (len(yte), 1)), yte)
for name, cols in sets.items():
    p = fit_predict_lgb(disc[cols].to_numpy(), ytr, val[cols].to_numpy())
    out["ll_" + name] = logloss_rows(p, yte)
    for c in range(3):
        out["p%d_%s" % (c, name)] = p[:, c]
    q = fit_predict_logit(disc[cols].to_numpy(), ytr, val[cols].to_numpy())
    out["lllog_" + name] = logloss_rows(q, yte)
    print(name, round(out["ll_" + name].mean(), 5), round(out["lllog_" + name].mean(), 5), flush=True)
out.to_pickle("data_cache/r06_preds.pkl")
a = compare(out, "ll_")
b = compare(out, "lllog_")
a.to_csv("results/r06_validation_lgb.csv", index=False)
b.to_csv("results/r06_validation_logit.csv", index=False)
out["month"] = out["day"] // 100
eco = pd.DataFrame([economic(out, val, 0.5, m, group="month") for m in ["M0", "M2", "M3"]])
eco.to_csv("results/r06_economic.csv", index=False)
shares = {"bear": float((yte == 0).mean()), "range": float((yte == 1).mean()), "bull": float((yte == 2).mean())}
print(shares)
pd.set_option("display.width", 200)
print(a.round(5).to_string())
print(b.round(5).to_string())
print(eco.round(3).to_string())
