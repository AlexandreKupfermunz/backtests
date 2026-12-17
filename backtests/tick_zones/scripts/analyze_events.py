"""Analysis of an events file written by the level engine.
Usage: python3 analyze_events.py events.bin output_name"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *

EV_DT = np.dtype([("id", "<i4"), ("day", "<i4"), ("price", "<i4"), ("family", "<i4"), ("kind", "<i4"),
                  ("t", "<i4"), ("from_above", "<i4"), ("race", "<i4", 3),
                  ("fade", "<f4", 15), ("brk", "<f4", 15)])
STOPS = [4, 8, 15]
TGTS = [4, 8, 16, 32, 64]
COMM = 0.75


def load(fn):
    e = np.fromfile(os.path.join(DATA, fn), dtype=EV_DT)
    return e


def cluster_stats(val, day):
    """mean and t with standard errors clustered by day"""
    df = pd.DataFrame({"v": val, "d": day})
    g = df.groupby("d").v.agg(["sum", "count"])
    n = len(df)
    if n < 10 or len(g) < 5:
        return np.nan, np.nan, n
    m = df.v.mean()
    resid = g["sum"] - m * g["count"]
    se = np.sqrt((resid ** 2).sum()) / n
    if se == 0:
        return m, np.nan, n
    return m, m / se, n


def table(e, base_of, label_of):
    rows = []
    per = period_of(e["day"])
    base = np.array([base_of(k) for k in e["kind"]])
    plac = e["kind"] >= 100
    for b in sorted(set(base)):
        for pname in ["discovery", "validation"]:
            for is_p in [False, True]:
                msk = (base == b) & (per == pname) & (plac == is_p)
                if msk.sum() == 0:
                    continue
                x = e[msk]
                r = {"base": label_of(b), "placebo": is_p, "period": pname, "n": int(msk.sum()),
                     "days": len(np.unique(x["day"]))}
                for k, B in enumerate([10, 20, 40]):
                    res = x["race"][:, k]
                    rr = (res == 1).sum() / max(1, (res != 0).sum())
                    r["rejet_%d" % B] = round(rr, 4)
                for kind_t, arr in [("fade", x["fade"]), ("brk", x["brk"])]:
                    for si, s in enumerate(STOPS):
                        for gi, g in enumerate(TGTS):
                            v = arr[:, si * 5 + gi] - COMM
                            m, t, n = cluster_stats(v, x["day"])
                            r["%s_s%d_t%d_m" % (kind_t, s, g)] = m
                            r["%s_s%d_t%d_t" % (kind_t, s, g)] = t
                rows.append(r)
    return pd.DataFrame(rows)


def compare(T):
    """zone - placebo gap per cell (approximation: independent errors)"""
    out = []
    cols = [c[:-2] for c in T.columns if c.endswith("_m")]
    for (b, pname), g in T.groupby(["base", "period"]):
        z = g[~g.placebo]
        p = g[g.placebo]
        if len(z) == 0 or len(p) == 0:
            continue
        z = z.iloc[0]; p = p.iloc[0]
        for c in cols:
            mz, tz, mp, tp = z[c + "_m"], z[c + "_t"], p[c + "_m"], p[c + "_t"]
            if pd.isna(tz) or pd.isna(tp) or tz == 0 or tp == 0:
                continue
            sz = abs(mz / tz); sp = abs(mp / tp)
            d = mz - mp
            td = d / np.sqrt(sz ** 2 + sp ** 2)
            out.append({"base": b, "period": pname, "cell": c, "n": z["n"], "m_zone": mz, "t_zone": tz,
                        "m_placebo": mp, "diff": d, "t_diff": td})
    return pd.DataFrame(out)


def bh(p, q=0.10):
    p = np.asarray(p); n = len(p); o = np.argsort(p)
    thr = q * np.arange(1, n + 1) / n
    ok = p[o] <= thr
    k = np.max(np.nonzero(ok)[0]) + 1 if ok.any() else 0
    res = np.zeros(n, bool); res[o[:k]] = True
    return res


if __name__ == "__main__":
    from scipy.stats import norm
    fn, name = sys.argv[1], sys.argv[2]
    e = load(fn)
    fam = int(e["family"][0])
    if fam == 1:
        labels = {1: "x000/x500", 2: "x00", 3: "x50", 4: "x25/x75", 9: "placebo"}
        base_of = lambda k: 9 if k >= 100 else k
        # the round-number placebo is the reference for every kind: we duplicate it
        T = table(e, base_of, lambda b: labels[b])
        P = T[T.base == "placebo"].copy()
        rows = [T[T.base != "placebo"]]
        for b in ["x000/x500", "x00", "x50", "x25/x75"]:
            q = P.copy(); q["base"] = b; q["placebo"] = True; rows.append(q)
        T = pd.concat(rows)
    else:
        labels = {10: "prev day high", 11: "prev day low", 12: "prev day close", 13: "prev day POC", 14: "prev day VAH",
                  15: "prev day VAL", 16: "overnight high", 17: "overnight low", 22: "naked POC -2", 23: "naked POC -3",
                  24: "naked POC -4", 25: "naked POC -5", 30: "abs support 0.03", 31: "abs support 0.05", 32: "abs support 0.08",
                  40: "abs resist 0.03", 41: "abs resist 0.05", 42: "abs resist 0.08"}
        base_of = lambda k: k - 100 if k >= 100 else k
        T = table(e, base_of, lambda b: labels.get(b, str(b)))
    T.to_csv(os.path.join(ROOT, "results", name + "_table.csv"), index=False)
    C = compare(T)
    C.to_csv(os.path.join(ROOT, "results", name + "_compare.csv"), index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
    print(T[["base", "placebo", "period", "n", "days", "rejet_10", "rejet_20", "rejet_40"]].to_string(index=False))
    D = C[C.period == "discovery"].copy()
    D["p"] = 2 * (1 - norm.cdf(D.t_diff.abs()))
    D["bh"] = bh(D.p.values)
    D["cand"] = D.bh & (D.m_zone > 0) & (D.t_zone > 2) & (D.t_diff > 2)
    print("\ndiscovery cells:", len(D), " zone net>0 & t>2:", int(((D.m_zone > 0) & (D.t_zone > 2)).sum()),
          " placebo net>0:", int((D.m_placebo > 0).sum()), " t_diff>2:", int((D.t_diff > 2).sum()),
          " t_diff<-2:", int((D.t_diff < -2).sum()), " BH:", int(D.bh.sum()), " candidats:", int(D.cand.sum()))
    print(D.sort_values("t_diff", ascending=False).head(12)[["base", "cell", "n", "m_zone", "t_zone", "m_placebo", "diff", "t_diff", "bh"]].to_string(index=False))
    V = C[C.period == "validation"].set_index(["base", "cell"])
    top = D.sort_values("t_diff", ascending=False).head(12)
    print("\nsame cells in validation:")
    for _, r in top.iterrows():
        k = (r.base, r.cell)
        if k in V.index:
            v = V.loc[k]
            print("  %-16s %-14s n=%5d  net %+.2f (t %+.2f)  placebo %+.2f  ecart t %+.2f" % (r.base, r.cell, v.n, v.m_zone, v.t_zone, v.m_placebo, v.t_diff))
    D.to_csv(os.path.join(ROOT, "results", name + "_discovery_cells.csv"), index=False)
