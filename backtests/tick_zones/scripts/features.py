"""Features per minute (RTH 09:30-15:59) and future targets. Everything is known at the end of the minute."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *

M = pd.read_parquet(os.path.join(DATA, "minutes.parquet"))
S = pd.read_csv(os.path.join(DATA, "sessions.csv"), index_col=0)
okS = S[S.ok]
t = M.index.values.astype(np.int64) * 60
M["day"] = session_day(t)
M["tod"] = ((t + 6 * 3600) % 86400 - 6 * 3600) // 60
M = M[M.day.isin(okS.index)]
for c in ["o", "h", "l", "c"]:
    M[c] = M[c] / 4.0
R = M[(M.tod >= 570) & (M.tod < 960)].copy()

g = R.groupby("day")
R["dc"] = g.c.diff().abs()
R["delta"] = R.askv - R.bidv
R["bigd"] = R.big_a.astype(float) - R.big_b
R["sweepd"] = R.sweep_a.astype(float) - R.sweep_b
R["bigs"] = R.big_a.astype(float) + R.big_b
R["sweeps"] = R.sweep_a.astype(float) + R.sweep_b
F = pd.DataFrame(index=R.index)
F["day"] = R.day; F["tod"] = R.tod; F["c"] = R.c
for w in (5, 15, 60):
    F["rv%d" % w] = g.dc.rolling(w, min_periods=1).sum().values
    F["ret%d" % w] = R.c - g.c.shift(w)
    F["delta%d" % w] = g.delta.rolling(w, min_periods=1).sum().values / (g.vol.rolling(w, min_periods=1).sum().values + 1)
F["range30"] = g.h.rolling(30, min_periods=1).max().values - g.l.rolling(30, min_periods=1).min().values
F["ret_open"] = R.c - g.o.transform("first")
for w in (1, 5):
    F["bigd%d" % w] = g.bigd.rolling(w, min_periods=1).sum().values
    F["sweepd%d" % w] = g.sweepd.rolling(w, min_periods=1).sum().values
F["delta1"] = R.delta / (R.vol + 1)
F["bigs5"] = g.bigs.rolling(5, min_periods=1).sum().values
F["sweeps5"] = g.sweeps.rolling(5, min_periods=1).sum().values
F["maxorder5"] = g.maxorder.rolling(5, min_periods=1).max().values
F["vol5"] = g.vol.rolling(5, min_periods=1).sum().values
# normal volume at this hour: median of the 20 previous sessions
piv = R.pivot_table(index="day", columns="tod", values="vol")
norm = piv.rolling(20, min_periods=5).median().shift(1)
nm = norm.stack().rename("volnorm").reset_index()
F = F.reset_index().merge(nm, on=["day", "tod"], how="left").set_index("minute")
F["vol5rel"] = F.vol5 / (5 * F.volnorm)
F["bigs5rel"] = F.bigs5 / (F.vol5 + 1)
F["sweeps5rel"] = F.sweeps5 / (F.vol5 + 1)
prev = okS.shift(1)
F["prev_range"] = F.day.map((prev.rth_high - prev.rth_low) / 4)
F["d_x00"] = ((F.c + 50) % 100) - 50
F["d_poc"] = F.c - F.day.map(prev.poc / 4)
F["d_onh"] = F.c - F.day.map(okS.on_high / 4)
F["d_onl"] = F.c - F.day.map(okS.on_low / 4)
# recent absorption (1T cells): max of the ratio over 5 min, per side
X = pd.read_parquet(os.path.join(DATA, "absorption_cells.parquet"))
for side, name in ((1, "abs_sup5"), (-1, "abs_res5")):
    a = X[X.side == side].groupby("minute").ratio.max()
    s = pd.Series(0.0, index=F.index); s.loc[s.index.intersection(a.index)] = a
    F[name] = s.groupby(F.day).rolling(5, min_periods=1).max().values
# cibles
hf = R.h.groupby(R.day); lf = R.l.groupby(R.day)
for w in (10, 30):
    fh = hf.transform(lambda x: x[::-1].rolling(w, min_periods=1).max()[::-1].shift(-1))
    fl = lf.transform(lambda x: x[::-1].rolling(w, min_periods=1).min()[::-1].shift(-1))
    F["fret%d" % w] = (g.c.shift(-w) - R.c).values
    F["fup%d" % w] = (fh - R.c).values
    F["fdn%d" % w] = (R.c - fl).values
    F["frange%d" % w] = (fh - fl).values
F["period"] = period_of(F.day.values)
F.to_parquet(os.path.join(DATA, "features.parquet"))
print(F.shape); print(F[["rv5", "range30", "vol5rel", "bigs5rel", "frange30", "fret30"]].describe().T)
