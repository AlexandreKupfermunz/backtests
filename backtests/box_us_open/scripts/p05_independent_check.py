"""
Step p05: independent recoding BY HAND (plain Python loops, nothing from lib/) of two frozen configs,
then comparison day by day with the grid (p02).

    A. ES : close5 | 1 trade | entry before 10:00 | exit 12:00 | SL 0.1 x ATR5 | no target | with the night
    B. NQ : retest | 1 trade | entry before 11:30 | exit 15:55 | SL 0.2 x ATR5 | TP 4 x box | against the night

    run: python p05_independent_check.py
    out: results/independent_check.csv
"""
import os
import sys

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(os.path.dirname(HERE), "data_cache")
OUT = os.path.join(os.path.dirname(HERE), "results")

NS_MIN = 60 * 10 ** 9
HOLIDAYS = set(["2024-01-01", "2024-01-15", "2024-02-19", "2024-03-29", "2024-05-27", "2024-06-19",
                "2024-07-04", "2024-09-02", "2024-11-28", "2024-12-25", "2025-01-01", "2025-01-09",
                "2025-01-20", "2025-02-17", "2025-04-18", "2025-05-26", "2025-06-19", "2025-07-04",
                "2025-09-01", "2025-11-27", "2025-12-25", "2026-01-01", "2026-01-19", "2026-02-16",
                "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26",
                "2026-12-25", "2024-07-03", "2024-11-29", "2024-12-24", "2025-07-03", "2025-11-28",
                "2025-12-24", "2026-11-27", "2026-12-24"])


def globex_atr5(ts, h, l, c):
    """Map: Globex date (session end day, 'YYYY-MM-DD') -> mean true range of the 5 previous sessions."""
    day_ns = 86400 * 10 ** 9
    sid = (ts + 6 * 3600 * 10 ** 9) // day_ns
    cuts = [0]
    for i in np.flatnonzero(sid[1:] != sid[:-1]):
        cuts.append(int(i) + 1)
    cuts.append(len(ts))
    trs = []
    keys = []
    prev = None
    for a, b in zip(cuts[:-1], cuts[1:]):
        hh = int(h[a:b].max())
        ll = int(l[a:b].min())
        if prev is None:
            trs.append(hh - ll)
        else:
            trs.append(max(hh, prev) - min(ll, prev))
        prev = int(c[b - 1])
        keys.append(pd.Timestamp(int(sid[a]) * day_ns).strftime("%Y-%m-%d"))
    out = {}
    for i in range(20, len(trs)):
        # the grid trades a day only when ATR20 also exists (20 previous sessions)
        out[keys[i]] = float(np.mean(trs[i - 5:i]))
    return out


def simulate_day(t, o, h, l, c, hi, lo, atr5, mode):
    slip = 1
    if np.isnan(atr5):
        return None
    if mode == "A":
        w_end = 10 * 60
        x_t = 12 * 60
    else:
        w_end = 11 * 60 + 30
        x_t = 15 * 60 + 55
    n = len(t)
    t = t.tolist()
    o = o.tolist()
    h = h.tolist()
    l = l.tolist()
    c = c.tolist()
    x = n
    for i in range(n):
        if t[i] >= x_t * NS_MIN:
            x = i
            break
    entry = None
    if mode == "A":
        for i in range(1, n):
            if t[i] // (5 * NS_MIN) != t[i - 1] // (5 * NS_MIN):
                end = (t[i - 1] // (5 * NS_MIN) + 1) * 5 * NS_MIN
                if end > w_end * NS_MIN:
                    break
                if c[i - 1] > hi:
                    entry = (i, o[i] + slip, 1)
                    break
                if c[i - 1] < lo:
                    entry = (i, o[i] - slip, -1)
                    break
    else:
        brk = None
        for i in range(n):
            if t[i] >= w_end * NS_MIN:
                break
            up = h[i] >= hi + 1
            dn = l[i] <= lo - 1
            if up and dn:
                return None
            if up:
                brk = (i, 1)
                break
            if dn:
                brk = (i, -1)
                break
        if brk is None:
            return None
        for j in range(brk[0] + 1, n):
            if t[j] >= w_end * NS_MIN:
                break
            if brk[1] == 1 and l[j] <= hi - 1:
                entry = (j, hi, 1)
                break
            if brk[1] == -1 and h[j] >= lo + 1:
                entry = (j, lo, -1)
                break
    if entry is None:
        return None
    e, E, side = entry
    if e >= x:
        return None
    if mode == "A":
        d_sl = max(2, int(round(0.1 * atr5)))
        tgt = None
    else:
        d_sl = max(2, int(round(0.2 * atr5)))
        tgt = E + side * max(1, int(round(4.0 * (hi - lo))))
    stop = E - side * d_sl
    for i in range(e, x):
        hit_stop = (side == 1 and l[i] <= stop) or (side == -1 and h[i] >= stop)
        hit_tgt = False
        if tgt is not None and i > e:
            hit_tgt = (side == 1 and h[i] >= tgt + 1) or (side == -1 and l[i] <= tgt - 1)
        if hit_stop:
            if i == e:
                px = stop - side * slip
            elif side == 1:
                px = min(stop, o[i]) - slip
            else:
                px = max(stop, o[i]) + slip
            return side, side * (px - E)
        if hit_tgt:
            return side, side * (tgt - E)
    if x < n:
        px = o[x] - side * slip
    else:
        px = c[n - 1] - side * slip
    return side, side * (px - E)


def run(asset, mode, sig_i, sl_i, tp_i):
    tab = pq.read_table(os.path.join(WORK, "bars_%s.parquet" % asset)).to_pandas()
    ts = tab["ts"].values
    h = tab["h"].values.astype(np.int64)
    l = tab["l"].values.astype(np.int64)
    o = tab["o"].values.astype(np.int64)
    c = tab["c"].values.astype(np.int64)
    atr5 = globex_atr5(ts, h, l, c)
    g = np.load(os.path.join(WORK, "grid_%s_s1.npz" % asset))
    dates = [str(v) for v in g["dates"]]
    night = g["night"]
    res = []
    for k, d in enumerate(dates):
        day0 = pd.Timestamp(d).value
        a = np.searchsorted(ts, day0 + 9 * 60 * NS_MIN)
        b = np.searchsorted(ts, day0 + (9 * 60 + 30) * NS_MIN)
        e = np.searchsorted(ts, day0 + 16 * 60 * NS_MIN)
        hi = int(h[a:b].max())
        lo = int(l[a:b].min())
        r = simulate_day(ts[b:e] - day0, o[b:e], h[b:e], l[b:e], c[b:e], hi, lo, atr5.get(d, np.nan), mode)
        mine = 0
        mine_n = 0
        if r is not None:
            side, p = r
            keep = False
            if mode == "A" and night[k] != 0 and side == night[k]:
                keep = True
            if mode == "B" and night[k] != 0 and side == -night[k]:
                keep = True
            if keep:
                mine = p
                mine_n = 1
        grid_n = int(g["ntr"][sig_i, sl_i, tp_i, k])
        grid_p = float(g["pnl"][sig_i, sl_i, tp_i, k, 0])
        side1 = int(g["side1"][sig_i, k])
        if mode == "A":
            gkeep = night[k] != 0 and side1 == night[k]
        else:
            gkeep = night[k] != 0 and side1 == -night[k]
        if not gkeep:
            grid_n = 0
            grid_p = 0.0
        res.append({"config": mode, "asset": asset, "date": d, "mine_trades": mine_n, "mine_pnl_ticks": mine,
                    "grid_trades": grid_n, "grid_pnl_ticks": grid_p})
    return pd.DataFrame(res)


def main():
    # sig index = entry*16 + (ntrades-1)*8 + pair ; pairs: (10:00,12:00)=1 ; (11:30,15:55)=7
    a = run("ES", "A", 1 * 16 + 0 * 8 + 1, 3, 11)
    b = run("NQ", "B", 2 * 16 + 0 * 8 + 7, 4, 10)
    df = pd.concat([a, b])
    df.to_csv(os.path.join(OUT, "independent_check.csv"), index=False)
    for name, sub in df.groupby("config"):
        same = (sub["mine_trades"] == sub["grid_trades"]) & (np.abs(sub["mine_pnl_ticks"] - sub["grid_pnl_ticks"]) < 1e-6)
        print(name, "days", len(sub), "trades mine", int(sub["mine_trades"].sum()), "grid", int(sub["grid_trades"].sum()),
              "identical days", int(same.sum()), "/", len(sub))
        if (~same).sum() > 0:
            print(sub[~same].head(10).to_string())


if __name__ == "__main__":
    main()
