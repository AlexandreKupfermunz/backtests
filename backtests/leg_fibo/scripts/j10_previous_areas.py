"""Step j10: overlap of the previous value areas with the zone, for every leg of events_<MKT>.npz -> previous_<MKT>.npz"""
import os
import sys

import numpy as np

import _paths  # noqa: F401
import config
from lib import bars as B
from lib import legs as G
from lib import previous as P
from lib import trend as T

for market in sys.argv[1:]:
    cfg = config.MARKETS[market]
    z = np.load(os.path.join(config.WORK, "events_%s.npz" % market))
    meta, ev = z["meta"], z["ev"]
    n = len(meta)
    cover = np.full((n, P.N_PREV), np.nan)
    inside = np.full((n, P.N_PREV), np.nan)
    rows_of = {}
    for i in range(n):
        rows_of.setdefault((int(meta[i, 0]), int(meta[i, 2]), float(meta[i, 3])), []).append(i)
    for day, b in B.iter_days(market):
        if B.period_of(day) < 0:
            continue
        x = [b[c] for c in ["ts", "o", "h", "l", "c", "bv", "av"]]
        for tf in config.TIMEFRAMES:
            cd = G.candles(*x, tf * B.MIN_NS)
            atr = G.atr_per_bar(b["ts"], cd, config.ATR_LEN)
            for k in config.K_LIST:
                rows = rows_of.get((day, tf, k), [])
                if not rows:
                    continue
                sw = P.swings(b["h"], b["l"], atr, k)
                va = P.swing_areas(*x[1:], sw, cfg["row"], cfg["method"], config.VA_SHARE)
                for i in rows:
                    cover[i], inside[i] = P.overlap(ev[i, 0], ev[i, 1], int(ev[i, 2]), int(meta[i, 1]), sw, va,
                                                    config.ZONE_LO, config.ZONE_HI)
    m = np.load(os.path.join(config.WORK, "minutes_%s.npz" % market))
    minutes = {"start": m["start"], "h": m["h"], "l": m["l"], "c": m["c"]}
    react = np.where(np.isnan(ev[:, 24]), 0, ev[:, 24]).astype(np.int64)
    out = {"cover": cover, "inside": inside}
    for name, length in [("30m", 30), ("1h", 60), ("4h", 240)]:
        cd = T.resample(minutes, length)
        val = T.trend_ema(cd)
        for word, when in [("conf", z["t_conf"]), ("react", react)]:
            i = np.searchsorted(cd["end"], when, side="right") - 1
            out[word + "_" + name] = (meta[:, 1] * np.where(i >= 0, val[np.maximum(i, 0)], 0)).astype(np.int8)
    np.savez(os.path.join(config.WORK, "previous_%s.npz" % market), **out)
    print(market, "legs", n, "with 3 previous legs", np.isfinite(cover[:, 2]).mean().round(3))
