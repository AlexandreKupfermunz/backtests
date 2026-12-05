# r04: nested models M0 -> M3, walk-forward on the discovery period.
import sys
import json
import numpy as np
import pandas as pd
import _paths  # noqa: F401  (vwap_regimes/ on sys.path and as working folder)
from lib.features import feature_groups
from lib.models import fit_predict_lgb, fit_predict_logit, logloss_rows

K = "0.5"
d = pd.read_pickle("data_cache/dataset.pkl")
d = d[(d["period"] == "discovery") & (d["lab_" + K] >= 0)].reset_index(drop=True)
y = d["lab_" + K].to_numpy().astype(int)  # 0 bear, 1 range, 2 bull
sets = feature_groups(d.columns)
days = np.sort(d["day"].unique())
blocks = np.array_split(days, 7)

preds = []
for bi in range(1, 7):
    test_days = blocks[bi]
    train_days = np.concatenate(blocks[:bi])[:-1]  # 1 day embargo
    tr = d["day"].isin(train_days).to_numpy()
    te = d["day"].isin(test_days).to_numpy()
    out = pd.DataFrame({"day": d.loc[te, "day"].to_numpy(), "m": d.loc[te, "m"].to_numpy(),
                        "y": y[te], "block": bi})
    prior = np.bincount(y[tr], minlength=3) / tr.sum()
    out["ll_prior"] = logloss_rows(np.tile(prior, (te.sum(), 1)), y[te])
    for name, cols in sets.items():
        Xtr = d.loc[tr, cols].to_numpy()
        Xte = d.loc[te, cols].to_numpy()
        p = fit_predict_lgb(Xtr, y[tr], Xte)
        out["ll_" + name] = logloss_rows(p, y[te])
        for c in range(3):
            out["p%d_%s" % (c, name)] = p[:, c]
        q = fit_predict_logit(Xtr, y[tr], Xte)
        out["lllog_" + name] = logloss_rows(q, y[te])
        print("block", bi, name, round(out["ll_" + name].mean(), 5), round(out["lllog_" + name].mean(), 5), flush=True)
    preds.append(out)
pd.concat(preds).to_pickle("data_cache/r04_preds.pkl")
print("done")
