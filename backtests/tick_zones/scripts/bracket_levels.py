"""Bracket at +-5 points every 30 min (10:00 -> 15:00), active for 15 min.
Each bracket is ranked by decile of the predicted size of the next 30 minutes
(LightGBM on hour + recent volatility; discovery: cross-prediction in 2 halves, validation: model of the discovery)."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
from make_levels_static import LEVEL_DT
import lightgbm as lgb

F = pd.read_parquet(os.path.join(DATA, "features.parquet"))
F = F[F.frange30.notna() & F.period.isin(["discovery", "validation"])].copy()
COLS = ["tod", "rv5", "rv15", "rv60", "range30", "prev_range"]
mk = lambda: lgb.LGBMRegressor(n_estimators=300, learning_rate=0.03, min_child_samples=500, verbose=-1)
D = F[F.period == "discovery"]; days = np.sort(D.day.unique()); half = days[len(days) // 2]
F["pred"] = np.nan
for tr, te in ((D.day < half, D.day >= half), (D.day >= half, D.day < half)):
    m = mk().fit(D[tr][COLS], np.log1p(D[tr].frange30))
    F.loc[D[te].index, "pred"] = m.predict(D[te][COLS])
m = mk().fit(D[COLS], np.log1p(D.frange30))
V = F.period == "validation"
F.loc[V, "pred"] = m.predict(F.loc[V, COLS])
F["dec"] = F.groupby("period").pred.transform(lambda x: pd.qcut(x, 10, labels=False))
G = F[F.tod.isin(range(600, 901, 30))]
out = []; nid = 7000000
for minute, r in G.iterrows():
    t0 = int(minute + 1) * 60; t1 = t0 + 900
    c = int(round(r.c * 4))
    for sgn, kind in ((1, 60), (-1, 61)):
        out.append((int(r.day), c + sgn * 20, t0, t1, 5, kind, 0, nid)); nid += 1
arr = np.array(out, dtype=LEVEL_DT); arr.tofile(os.path.join(DATA, "levels_bracket.bin"))
G[["day", "dec", "period", "frange30"]].assign(t0=(G.index.values + 1) * 60).to_parquet(os.path.join(DATA, "bracket_meta.parquet"))
print(len(arr))
