"""1) Can we predict the size of the next 30 minutes better than with the hour and the recent volatility?
2) Does order flow predict the direction? Rank IC (Spearman) per period, global ranks."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
import lightgbm as lgb

F = pd.read_parquet(os.path.join(DATA, "features.parquet"))
F = F[(F.tod >= 575) & (F.tod <= 900)].dropna(subset=["frange30", "fret30", "vol5rel"])
D = F[F.period == "discovery"]; V = F[F.period == "validation"]

BASE = ["tod", "rv5", "rv15", "rv60", "range30", "prev_range"]
FLOW = ["vol5rel", "bigs5rel", "sweeps5rel", "maxorder5", "delta1", "delta5", "delta15", "delta60",
        "bigd1", "bigd5", "sweepd1", "sweepd5", "abs_sup5", "abs_res5"]
CTX = ["ret5", "ret15", "ret60", "ret_open", "d_x00", "d_poc", "d_onh", "d_onl"]


def fit(cols, y, obj="regression"):
    m = lgb.LGBMRegressor(n_estimators=300, learning_rate=0.03, num_leaves=31, min_child_samples=500,
                          subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1, objective=obj)
    m.fit(D[cols], y(D))
    return m


def ic(a, b):
    return pd.Series(a).rank().corr(pd.Series(b).rank())


print("=== 1. size: log(range of the next 30 minutes)")
ylog = lambda X: np.log1p(X.frange30.values)
for name, cols in [("hour + recent vol", BASE), ("+ flow", BASE + FLOW), ("+ flow + context", BASE + FLOW + CTX)]:
    m = fit(cols, ylog)
    p = m.predict(V[cols])
    yv = ylog(V)
    r2 = 1 - ((yv - p) ** 2).sum() / ((yv - yv.mean()) ** 2).sum()
    top = V.frange30.values[p >= np.quantile(p, 0.9)].mean()
    print("  %-22s R2 validation %.3f  IC %.3f  mean range top decile %.1f pts (all %.1f)" % (name, r2, ic(p, yv), top, V.frange30.mean()))
    if name == "+ flux":
        imp = pd.Series(m.feature_importances_, cols).sort_values(ascending=False)
        print("    importance:", imp.head(8).to_dict())

print("\n=== 2. direction: rank IC with the return of the next 10 / 30 minutes")
rows = []
for f in FLOW + CTX:
    r = {"feature": f}
    for nm, X in (("D", D), ("V", V)):
        r[nm + "_ic10"] = ic(X[f], X.fret10)
        r[nm + "_ic30"] = ic(X[f], X.fret30)
    rows.append(r)
T = pd.DataFrame(rows).set_index("feature").round(4)
print(T.to_string())
print("\n  (typical |IC| of pure chance with ~%d minutes and autocorrelation: ~0.01-0.02)" % len(D))

print("\n=== 3. direction model (LightGBM), trained on discovery, tested on validation")
for w in (10, 30):
    cols = BASE + FLOW + CTX
    m = fit(cols, lambda X: X["fret%d" % w].values)
    p = m.predict(V[cols])
    yv = V["fret%d" % w].values
    q = pd.qcut(p, 10, labels=False, duplicates="drop")
    dec = pd.Series(yv).groupby(q).mean().round(2).to_dict()
    print("  horizon %d min: validation IC %.4f ; mean return per prediction decile: %s" % (w, ic(p, yv), dec))
