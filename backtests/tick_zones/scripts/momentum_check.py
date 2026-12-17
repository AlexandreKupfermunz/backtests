"""Does intraday momentum work in both directions? Global quintiles (thresholds from the discovery period)."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *

F = pd.read_parquet(os.path.join(DATA, "features.parquet"))
F = F[(F.tod >= 575) & (F.tod <= 900)].dropna(subset=["fret30"])
F["pos_on"] = (F.c - (F.c - F.d_onl)) / ((F.c - F.d_onl) - (F.c - F.d_onh) + 1e-9)   # 0 = overnight low, 1 = overnight high
F["pos_on"] = F.d_onl / (F.d_onl - F.d_onh + 1e-9)
for f in ["ret_open", "d_onl", "pos_on", "sweeps5rel"]:
    q = F[F.period == "discovery"][f].quantile([.2, .4, .6, .8]).values
    F["q"] = np.searchsorted(q, F[f])
    t = F[F.period.isin(["discovery", "validation"])].groupby(["period", "q"]).fret30.agg(["mean", "count"]).unstack(0)
    print("==", f, " (mean fret30 in points per quintile, thresholds", np.round(q, 2), ")")
    print(t["mean"].round(2).T.to_string())
    # measure: top mean - bottom mean and global mean (drift)
    for p in ["discovery", "validation"]:
        x = F[F.period == p]
        print("   %s : mean drift %+.2f ; Q5 - drift %+.2f ; Q1 - drift %+.2f" % (p, x.fret30.mean(), x[x.q == 4].fret30.mean() - x.fret30.mean(), x[x.q == 0].fret30.mean() - x.fret30.mean()))
