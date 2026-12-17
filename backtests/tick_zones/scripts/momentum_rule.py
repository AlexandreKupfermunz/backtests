"""Simple rule, pre-registered before computing: every 30 min (10:00 -> 15:00, exit 30 min later),
long if price is above the overnight high + x, short if it is below the overnight low - x, else nothing.
Cost 1.25 points per round trip (1 tick on entry, 1 tick on exit, 0.75 commission).
Comparison: being long (or short) at the same hours without any condition (drift)."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *

COST = 1.25
F = pd.read_parquet(os.path.join(DATA, "features.parquet"))
F = F[F.tod.isin(range(600, 931, 30)) & F.fret30.notna()].copy()
F["above"] = -F.d_onh      # > 0: below the overnight high
rows = []
for x in [0, 10, 25, 50]:
    L = F.d_onh > x
    Sh = F.d_onl < -x
    for p in ["discovery", "validation", "holdoutA"]:
        P = F.period == p
        for side, msk, sgn in (("long", L, 1), ("short", Sh, -1)):
            y = sgn * F.fret30[P & msk] - COST
            d = F.day[P & msk]
            g = y.groupby(d).sum(); n = len(y)
            m = y.mean(); t = m / (np.sqrt(((g - m * d.value_counts().reindex(g.index)) ** 2).sum()) / n) if n > 10 else np.nan
            drift = sgn * F.fret30[P].mean() - COST
            rows.append((x, p, side, n, round(m, 2), round(t, 2), round(drift, 2), round(m - drift, 2)))
T = pd.DataFrame(rows, columns=["x", "periode", "sens", "trades", "net_moyen", "t_jour", "derive_meme_heure", "ecart"])
print(T[T.periode != "holdoutA"].to_string(index=False))
T.to_csv(os.path.join(ROOT, "results", "momentum_rule.csv"), index=False)
