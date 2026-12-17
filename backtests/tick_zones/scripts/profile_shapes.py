"""Shapes of the previous day profile (volume and TPO), 80 % rule, next day depending on the shape."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyze_events import *

S = pd.read_csv(os.path.join(DATA, "sessions.csv"), index_col=0)
M = pd.read_parquet(os.path.join(DATA, "minutes.parquet"))
t = M.index.values.astype(np.int64) * 60
M["day"] = session_day(t); M["tod"] = ((t + 6 * 3600) % 86400 - 6 * 3600) // 60
R = M[(M.tod >= 570) & (M.tod < 960)].copy()
R["br"] = (R.tod - 570) // 30
ROW = 20   # 5 points

# --- TPO per session
tpo = {}
for day, g in R.groupby("day"):
    b = g.groupby("br").agg(h=("h", "max"), l=("l", "min"))
    lo = int(g.l.min() // ROW); hi = int(g.h.max() // ROW)
    cnt = np.zeros(hi - lo + 1, int)
    for r in b.itertuples():
        cnt[int(r.l // ROW) - lo: int(r.h // ROW) - lo + 1] += 1
    mid = (len(cnt) - 1) / 2
    i = int(np.argmax(cnt - 1e-6 * np.abs(np.arange(len(cnt)) - mid)))
    a, z, acc = i, i, cnt[i]
    while acc < 0.7 * cnt.sum():
        up = cnt[z + 1] if z + 1 < len(cnt) else -1
        dn = cnt[a - 1] if a - 1 >= 0 else -1
        if up >= dn:
            z += 1; acc += up
        else:
            a -= 1; acc += dn
    tpo[day] = ((lo + i) * ROW + ROW // 2, (lo + z + 1) * ROW, (lo + a) * ROW)
T3 = pd.DataFrame(tpo, index=["tpo_poc", "tpo_vah", "tpo_val"]).T
S = S.join(T3)
rng_ = S.rth_high - S.rth_low


def shape(poc):
    p = (poc - S.rth_low) / rng_
    s = pd.Series("D", index=S.index)
    s[p > 0.66] = "P"; s[p < 0.33] = "b"
    op = (S.rth_open - S.rth_low) / rng_; cl = (S.rth_close - S.rth_low) / rng_
    s[(op < 0.25) & (cl > 0.85)] = "tendance+"
    s[(op > 0.75) & (cl < 0.15)] = "tendance-"
    return s


S["shape_vol"] = shape(S.poc); S["shape_tpo"] = shape(S.tpo_poc)
S["period"] = period_of(S.index.values)
ok = S[S.ok].copy()
prev = ok.shift(1)
same = (ok.contract == prev.contract)
print("formes (volume) :", ok.shape_vol.value_counts().to_dict(), " | TPO :", ok.shape_tpo.value_counts().to_dict())

# ---------- A: previous day levels depending on the shape
E = load("ev_prior.bin")
base = np.where(E["kind"] >= 100, E["kind"] - 100, E["kind"])
pl = E["kind"] >= 100
names = {10: "high", 11: "low", 13: "POC", 14: "VAH", 15: "VAL"}
shp = pd.Series(prev.shape_vol.values, index=ok.index)
es = shp.reindex(E["day"]).values
print("\n== A. rejection at +-20 pts (resolved) and net fade s8/t16, depending on the shape of the previous day (volume)")
print("%-5s %-10s %-11s %6s %7s %7s | %6s %7s" % ("niv", "forme", "periode", "n", "rejet", "fade", "n_pl", "rejet"))
rowsA = []
for b, nm in names.items():
    for sh in ["P", "b", "D", "tendance+", "tendance-"]:
        for p in ["discovery", "validation"]:
            per = period_of(E["day"])
            m0 = (base == b) & (es == sh) & (per == p)
            z = E[m0 & ~pl]; q = E[m0 & pl]
            if len(z) < 20:
                continue
            rz = (z["race"][:, 1] == 1).sum() / max(1, (z["race"][:, 1] != 0).sum())
            rq = (q["race"][:, 1] == 1).sum() / max(1, (q["race"][:, 1] != 0).sum())
            fz = z["fade"][:, 7] - 0.75
            mz, tz, _ = cluster_stats(fz, z["day"])
            rowsA.append((nm, sh, p, len(z), rz, mz, tz, len(q), rq))
            print("%-5s %-10s %-11s %6d %7.3f %+6.2f(t%+.1f) | %6d %7.3f" % (nm, sh, p, len(z), rz, mz, tz, len(q), rq))
pd.DataFrame(rowsA, columns=["level", "shape", "period", "n", "reject20", "fade_net", "t", "n_placebo", "reject20_placebo"]).to_csv(os.path.join(ROOT, "results", "profile_A.csv"), index=False)

# ---------- B: 80 % rule
s = load_sec(["t", "h", "l", "c"])
TT, HH, LL, CC = s["t"], s["h"], s["l"], s["c"]
rowsB = []
for vname, vah_c, val_c in (("volume", "vah", "val"), ("TPO", "tpo_vah", "tpo_val")):
    for day, r in ok.iterrows():
        if not same.get(day, False):
            continue
        pv = prev.loc[day]; VAH = pv[vah_c]; VAL = pv[val_c]
        if pd.isna(VAH) or VAH - VAL < 20:
            continue
        o = r.rth_open
        if o > VAH:
            side = -1   # came back in from the top, targets VAL
        elif o < VAL:
            side = 1
        else:
            continue
        g = R[R.day == day]
        b = g.groupby("br").agg(h=("h", "max"), l=("l", "min"), c=("c", "last"))
        inside = (b.l <= VAH) & (b.h >= VAL)
        k = None
        for j in range(1, len(b)):
            if j <= 11 and inside.iloc[j] and inside.iloc[j - 1] and b.index[j] >= 1:
                k = b.index[j]; break
        if k is None:
            continue
        te = day * 86400 + (570 + 30 * (k + 1)) * 60
        i = np.searchsorted(TT, te)
        entry = CC[i - 1] + side      # 1 tick de glissement
        target = VAL if side == -1 else VAH
        d = side * (target - entry)
        if d < 8:
            continue
        flat = day * 86400 + 15 * 3600 + 55 * 60
        stops = {"miroir": entry - side * d, "hors_VA": (VAH + 1) if side == -1 else (VAL - 1)}
        res = {}
        for sn, sp in stops.items():
            out = None; j = i
            while j < len(TT) and TT[j] < flat:
                if side == 1:
                    hs = LL[j] <= sp; ht = HH[j] >= target + 1
                else:
                    hs = HH[j] >= sp; ht = LL[j] <= target - 1
                if hs:
                    out = (side * (sp - entry) - 1, "stop"); break
                if ht:
                    out = (side * (target - entry), "cible"); break
                j += 1
            if out is None:
                out = (side * (CC[j - 1] - entry) - 1, "temps")
            res[sn] = out
        rowsB.append((vname, day, r.period, side, d / 4, res["miroir"][1], res["miroir"][0] / 4 - 0.75,
                      res["hors_VA"][1], res["hors_VA"][0] / 4 - 0.75, abs(entry - stops["hors_VA"]) / 4))
B = pd.DataFrame(rowsB, columns=["va", "day", "period", "side", "dist", "issue_miroir", "pnl_miroir", "issue_horsVA", "pnl_horsVA", "risque_horsVA"])
B.to_csv(os.path.join(ROOT, "results", "profile_B_80pct.csv"), index=False)
print("\n== B. 80 % rule")
for (v, p), x in B[B.period.isin(["discovery", "validation"])].groupby(["va", "period"]):
    res = x[x.issue_miroir != "temps"]
    hit = (res.issue_miroir == "cible").mean()
    m1 = x.pnl_miroir.mean(); t1 = m1 / (x.pnl_miroir.std() / np.sqrt(len(x)))
    m2 = x.pnl_horsVA.mean(); t2 = m2 / (x.pnl_horsVA.std() / np.sqrt(len(x)))
    hv = (x.issue_horsVA == "cible").mean()
    print("  VA %-6s %-10s n=%3d  target before mirror %.0f %% (chance 50 %%)  net %+.2f pts (t %+.2f) | stop outside VA: target %.0f %%, net %+.2f (t %+.2f), distance %.0f / risque %.0f pts" % (
        v, p, len(x), 100 * hit, m1, t1, 100 * hv, m2, t2, x.dist.mean(), x.risque_horsVA.mean()))

# ---------- C: next day depending on the shape
C = ok[same].copy()
C["shape_prev"] = prev.shape_vol[same]; C["shape_prev_tpo"] = prev.shape_tpo[same]
C["oc"] = (C.rth_close - C.rth_open) / 4
C["gap"] = (C.rth_open - prev.rth_close[same]) / 4
print("\n== C. next day (points), volume shape of the previous day")
for col in ["shape_prev", "shape_prev_tpo"]:
    print(" ", col)
    print(C[C.period.isin(["discovery", "validation"])].groupby([col, "period"])[["oc", "gap"]].agg(["mean", "count"]).round(1).unstack(1).to_string())
