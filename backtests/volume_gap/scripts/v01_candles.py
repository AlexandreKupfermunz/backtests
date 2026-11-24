"""
Step v01: session bars and candles of t = 1, 2, 3, 5 minutes with their footprint (rows of 1 tick).

    data_cache/bars_<MKT>.npz         bars of the kept days (ts, o, h, l, c), used to simulate the trades
    data_cache/candles_<MKT>_<t>.npz  candles + footprint + day + ATR
Run:  python v01_candles.py NQ ES
"""
import os
import sys
import time

import numpy as np

import _paths  # noqa: F401
import config
from lib import bars as B
from lib import footprint as F


def atr_by_day(day, H, L, C, n):
    """ATR of the last n candles (true range), restarted every day. NaN for the first n - 1 candles."""
    out = np.full(len(H), np.nan)
    tr = (H - L).astype(np.float64)
    prev_c = np.roll(C, 1)
    same = np.concatenate([[False], day[1:] == day[:-1]])
    tr_full = np.maximum(tr, np.maximum(np.abs(H - prev_c), np.abs(L - prev_c)))
    tr = np.where(same, tr_full, tr)
    starts = np.concatenate([[0], np.flatnonzero(np.diff(day)) + 1, [len(day)]])
    for a, b in zip(starts[:-1], starts[1:]):
        if b - a >= n:
            cs = np.cumsum(tr[a:b])
            avg = np.empty(b - a)
            avg[:n - 1] = np.nan
            avg[n - 1] = cs[n - 1] / n
            avg[n:] = (cs[n:] - cs[:-n]) / n
            out[a:b] = avg
    return out


def main():
    for mkt in sys.argv[1:]:
        t0 = time.time()
        bars = B.load_session_bars(mkt)
        days = B.good_days(bars["ts"])
        bday = bars["ts"] // B.DAY_NS
        keep = np.isin(bday, days)
        for c in B.COLS:
            bars[c] = bars[c][keep]
        print(mkt, "bars", len(bars["ts"]), "days", len(days), round(time.time() - t0), "s", flush=True)
        np.savez(os.path.join(config.WORK, "bars_%s.npz" % mkt), ts=bars["ts"], o=bars["o"], h=bars["h"],
                 l=bars["l"], c=bars["c"])
        method = config.MARKETS[mkt][2]
        for t in config.TIMEFRAMES:
            cd = F.build_candles(bars["ts"], bars["o"], bars["h"], bars["l"], bars["c"], bars["bv"], bars["av"],
                                 t, method)
            cd["day"] = cd["start"] // B.DAY_NS
            cd["atr"] = atr_by_day(cd["day"], cd["H"], cd["L"], cd["C"], config.ATR_LEN)
            np.savez(os.path.join(config.WORK, "candles_%s_%d.npz" % (mkt, t)), **cd)
            print(mkt, "t =", t, "candles", len(cd["O"]), "levels", len(cd["prof_bid"]),
                  round(time.time() - t0), "s", flush=True)


if __name__ == "__main__":
    main()
