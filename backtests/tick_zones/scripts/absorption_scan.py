"""Distribution of absorption: aggressive volume at one price over 5 minutes, while this price stays the edge of the window.
Support: aggressive sellers (bidv) at the lowest price of the window (or 1 tick above).
Resistance: aggressive buyers (askv) at the highest price of the window (or 1 tick below)."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *

W = 5


def session_cells(fp_day, day):
    """fp_day: RTH footprint of one session. Returns the candidates (minute, price, side, volume, share of the side)."""
    mins = fp_day["minute"]
    m0 = mins.min(); m1 = mins.max()
    p0 = fp_day["price"].min(); p1 = fp_day["price"].max()
    nm = m1 - m0 + 1; npx = p1 - p0 + 1
    B = np.zeros((nm, npx), np.int32); A = np.zeros((nm, npx), np.int32)
    np.add.at(B, (mins - m0, fp_day["price"] - p0), fp_day["bidv"])
    np.add.at(A, (mins - m0, fp_day["price"] - p0), fp_day["askv"])
    traded = (A + B) > 0
    lo = np.where(traded.any(1), np.argmax(traded, 1), 10 ** 9)
    hi = np.where(traded.any(1), npx - 1 - np.argmax(traded[:, ::-1], 1), -1)
    cs_b = np.cumsum(B, 0); cs_a = np.cumsum(A, 0)
    out = []
    for i in range(W - 1, nm):
        j = i - W + 1
        wb = cs_b[i] - (cs_b[j - 1] if j > 0 else 0)
        wa = cs_a[i] - (cs_a[j - 1] if j > 0 else 0)
        wlo = lo[j:i + 1].min(); whi = hi[j:i + 1].max()
        if whi < 0:
            continue
        for k in (wlo, wlo + 1):
            if 0 <= k < npx and wb[k] > 0:
                out.append((day, m0 + i, p0 + k, 1, wb[k], wb[k] / max(1, wb[k] + wa[k]), p0 + wlo))
        for k in (whi, whi - 1):
            if 0 <= k < npx and wa[k] > 0:
                out.append((day, m0 + i, p0 + k, -1, wa[k], wa[k] / max(1, wb[k] + wa[k]), p0 + whi))
    return out


if __name__ == "__main__":
    S = pd.read_csv(os.path.join(DATA, "sessions.csv"), index_col=0)
    ok = set(S.index[S.ok])
    rows = []
    for k in range(1, 5):
        fp = np.fromfile(os.path.join(DATA, "fp_%d.bin" % k), dtype=FP_DT)
        tm = fp["minute"].astype(np.int64) * 60
        d = session_day(tm)
        td = (tm + 6 * 3600) % 86400 - 6 * 3600
        m = (td >= 9 * 3600 + 1800) & (td < 15 * 3600 + 1800)
        fp = fp[m]; d = d[m]
        cut = np.nonzero(np.diff(d))[0] + 1
        for seg_d, seg in zip(np.split(d, cut), np.split(fp, cut)):
            if len(seg) == 0 or seg_d[0] not in ok:
                continue
            rows.extend(session_cells(seg, int(seg_d[0])))
        del fp
    X = pd.DataFrame(rows, columns=["day", "minute", "price", "side", "vol", "share", "edge"])
    X = X.groupby(["day", "minute", "price", "side"], as_index=False).first()
    vpm = (S.rth_vol / 390).shift(1)   # volume per minute of the previous session (known in advance)
    X["vpm_prev"] = X.day.map(vpm)
    X["ratio"] = X.vol / X.vpm_prev
    X = X[X.ratio.notna()]
    X.to_parquet(os.path.join(DATA, "absorption_cells.parquet"))
    print(len(X)); print(X.ratio.describe(percentiles=[.5, .9, .99, .999, .9999]))
    per = period_of(X.day.values)
    for q in [0.15, 0.25, 0.4, 0.6]:
        y = X[(X.ratio >= q) & (per == "discovery")]
        print(q, "cells/day (discovery):", round(len(y) / 387, 1), " days with at least one:", y.day.nunique())
