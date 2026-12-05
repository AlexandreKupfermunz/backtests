# r03: univariate test (discovery only).
# Spearman with GLOBAL ranks between each feature and R = 15 min return / ATR,
# t computed on the daily means. Plus the residual of dnorm after OLS on M1.
import sys
import json
import numpy as np
import pandas as pd
from scipy.stats import rankdata
import _paths  # noqa: F401  (vwap_regimes/ on sys.path and as working folder)
from lib.features import feature_groups

d = pd.read_pickle("data_cache/dataset.pkl")
d = d[d["period"] == "discovery"].reset_index(drop=True)
sets = feature_groups(d.columns)
feats = sets["M3"]


def ranked(x):
    r = rankdata(x) / len(x)
    return (r - r.mean()) / r.std()


def daily_t(x, y, days):
    prod = pd.Series(ranked(x) * ranked(y)).groupby(days).mean()
    return float(prod.mean()), float(prod.mean() / prod.std() * np.sqrt(len(prod)))


def residual(target, X):
    Xc = np.column_stack([np.ones(len(X)), X])
    beta, *_ = np.linalg.lstsq(Xc, target, rcond=None)
    return target - Xc @ beta


R = d["R"].to_numpy()
days = d["day"].to_numpy()
rows = []
for c in feats:
    rho, t = daily_t(d[c].to_numpy(), R, days)
    rows.append({"feature": c, "rho": rho, "t": t, "kind": "raw"})
X1 = d[sets["M1"]].to_numpy()
for c in sets["M2"][len(sets["M1"]):] + sets["M3"][len(sets["M2"]):]:
    res = residual(d[c].to_numpy(), X1)
    rho, t = daily_t(res, R, days)
    rows.append({"feature": c, "rho": rho, "t": t, "kind": "residual_vs_M1"})
out = pd.DataFrame(rows)
out.to_csv("results/r03_univariate.csv", index=False)

# deciles of dnorm_5 and dnorm_15: mean future return and share of each label
dec_rows = []
for c in ["dnorm_1", "dnorm_5", "dnorm_15", "dnorm_60", "dd_time_5", "dd_h_1_5", "cvd_5", "ret_5"]:
    q = pd.qcut(d[c].rank(method="first"), 10, labels=False)
    g = d.groupby(q)
    for qi, gg in g:
        dec_rows.append({"feature": c, "decile": int(qi) + 1, "mean": float(gg[c].mean()),
                         "R_mean": float(gg["R"].mean()),
                         "R_ticks": float((gg["R"] * gg["atr"]).mean()),
                         "bull": float((gg["lab_0.5"] == 2).mean()),
                         "bear": float((gg["lab_0.5"] == 0).mean()),
                         "range": float((gg["lab_0.5"] == 1).mean()),
                         "abs_R": float(gg["R"].abs().mean())})
pd.DataFrame(dec_rows).to_csv("results/r03_deciles.csv", index=False)

# |R| (future volatility): does dnorm predict the size of the move rather than its direction?
rows_abs = []
for c in feats:
    rho, t = daily_t(d[c].to_numpy(), np.abs(R), days)
    rows_abs.append({"feature": c, "rho_absR": rho, "t_absR": t})
pd.DataFrame(rows_abs).to_csv("results/r03_abs_return.csv", index=False)
pd.set_option("display.width", 200)
print(out.round(4).to_string())
print(pd.DataFrame(rows_abs).round(4).to_string())
