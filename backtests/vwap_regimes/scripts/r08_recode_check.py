# r08: independent recode (simple loops on the raw seconds, no grid)
# of dnorm_5, vwapdist_15, cvd_60, atr and the label for 300 random rows.
import numpy as np
import pandas as pd

import _paths  # noqa: F401  (vwap_regimes/ on sys.path and as working folder)

d = pd.read_pickle("data_cache/dataset.pkl")
d = d[d["period"] != "holdout"].sample(300, random_state=7)
raw = np.load("data_cache/nq_1s_ny.npz")
day = raw["day"]
order = np.lexsort((raw["sec"], day))
cols = {k: raw[k][order] for k in ["day", "sec", "h", "l", "c", "av", "bv"]}

bad = 0
for _, r in d.iterrows():
    sel = cols["day"] == r["day"]
    sec = cols["sec"][sel]
    h = cols["h"][sel]
    l = cols["l"][sel]
    c = cols["c"][sel]
    av = cols["av"][sel].astype(float)
    bv = cols["bv"][sel].astype(float)
    T = 8 * 3600 + int(r["m"]) * 60

    def win(a, b):
        return (sec >= a) & (sec < b)

    # ATR
    rngs = []
    for j in range(8):
        w = win(T - 900 * (j + 1), T - 900 * j)
        rngs.append(h[w].max() - l[w].min())
    atr = max(np.mean(rngs), 4.0)
    # dnorm_5
    w = win(T - 300, T)
    tp = (h[w] + l[w] + c[w]) / 3.0
    vb = (av[w] * tp).sum() / av[w].sum()
    vs = (bv[w] * tp).sum() / bv[w].sum()
    rng = h[w].max() - l[w].min()
    scale = atr * np.sqrt(5 / 15)
    dnorm5 = (vb - vs) / max(rng, 0.1 * scale)
    # vwapdist_15
    w = win(T - 900, T)
    tp = (h[w] + l[w] + c[w]) / 3.0
    vw = ((av[w] + bv[w]) * tp).sum() / (av[w] + bv[w]).sum()
    close = c[sec < T][-1]
    vd15 = (close - vw) / atr
    # cvd_60
    w = win(T - 3600, T)
    cvd60 = (av[w].sum() - bv[w].sum()) / (av[w].sum() + bv[w].sum())
    # label: P0 = close of the last second <= T
    p0 = c[sec <= T][-1]
    K = 0.5 * atr
    lab = 1
    for s in range(T + 1, T + 901):
        i = np.searchsorted(sec, s)
        if i < len(sec) and sec[i] == s:
            up = h[i] >= p0 + K
            dn = l[i] <= p0 - K
            if up and dn:
                lab = -1
                break
            if up:
                lab = 2
                break
            if dn:
                lab = 0
                break
    checks = [abs(atr - r["atr"]) < 1e-6, abs(dnorm5 - r["dnorm_5"]) < 1e-6,
              abs(vd15 - r["vwapdist_15"]) < 1e-6, abs(cvd60 - r["cvd_60"]) < 1e-9,
              lab == r["lab_0.5"]]
    if not all(checks):
        bad += 1
        print(r["day"], r["m"], checks, "atr", atr, r["atr"], "vd15", vd15, r["vwapdist_15"])
print("rows checked", len(d), "differences", bad)
