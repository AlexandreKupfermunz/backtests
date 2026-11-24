"""
Grid of settings: detection options, aggregation of outcomes by matrix products.
"""
import os

import numpy as np
import pandas as pd

import config
from lib import gaps as G
from lib import trades as T
from lib import bars as B

N_LIST = [1, 2, 3]
M_LIST = [1, 2]
X_LIST = [0.25, 0.33]
VOL_OPTIONS = [("none", 0.0), ("own", 0.6), ("own", 0.7), ("own", 0.8), ("comp", 0.6), ("comp", 0.7), ("comp", 0.8)]
POC_OPTIONS = [None, 0.35, 0.7]
IMB_OPTIONS = ["none", "n1", "n2", "n3", "s2", "s3"]
ATR_OPTIONS = [1.5, 2.0]


def detections():
    out = []
    for vm, thr in VOL_OPTIONS:
        for pd_ in POC_OPTIONS:
            for imb in IMB_OPTIONS:
                for a in ATR_OPTIONS:
                    out.append({"vol": vm, "thr": thr, "poc": pd_, "imb": imb, "atr": a})
    return out


DETECTIONS = detections()


def baseline_index(det_idx):
    """Index of the 'impulse only' detection with the same ATR option."""
    a = DETECTIONS[det_idx]["atr"]
    for j, d in enumerate(DETECTIONS):
        if d["vol"] == "none" and d["poc"] is None and d["imb"] == "none" and d["atr"] == a:
            return j
    return -1


def columns():
    """The 96 trading columns: (level, expiry, exit)."""
    out = []
    for lv in T.LEVELS:
        for xm in T.EXPIRIES:
            for ex in T.EXITS:
                out.append((lv, xm, ex[0]))
    return out


COLUMNS = columns()


def group_name(mkt, t, n, m, x):
    return "%s_t%d_n%d_m%d_x%d" % (mkt, t, n, m, int(round(x * 100)))


def groups():
    out = []
    for t in config.TIMEFRAMES:
        for n in N_LIST:
            for m in M_LIST:
                for x in X_LIST:
                    out.append((t, n, m, x))
    return out


def load_group(mkt, t, n, m, x, period):
    """Events and outcomes (events, 96) of one group, restricted to one period (0 disc, 1 val)."""
    name = group_name(mkt, t, n, m, x)
    ev = pd.read_parquet(os.path.join(config.WORK, "events_%s.parquet" % name))
    z = np.load(os.path.join(config.WORK, "outcomes_%s.npz" % name))
    per = B.period_of_days(ev["day"].values.astype(np.int64))
    keep = per == period
    ev = ev[keep].reset_index(drop=True)
    pnl = z["pnl"][keep].reshape(int(keep.sum()), -1)
    mir = z["mir"][keep].reshape(int(keep.sum()), -1)
    fill = z["fill_ts"][keep]
    return ev, pnl, mir, fill


def det_masks(ev):
    M = np.zeros((len(DETECTIONS), len(ev)), np.float32)
    rng = ev["rng_atr"].values
    for j, d in enumerate(DETECTIONS):
        ok = G.is_gap(ev, d["vol"], d["thr"], d["poc"], d["imb"]) & (rng >= d["atr"])
        M[j] = ok
    return M


def aggregate(M, pnl):
    """count, mean, t-stat of every (detection, column). pnl with NaN = no trade."""
    filled = (~np.isnan(pnl)).astype(np.float32)
    p0 = np.nan_to_num(pnl).astype(np.float32)
    cnt = M @ filled
    s = M @ p0
    sq = M @ (p0 * p0)
    return stats_from(cnt, s, sq)


def stats_from(cnt, s, sq):
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = s / cnt
        var = (sq - cnt * mean * mean) / (cnt - 1)
        sd = np.sqrt(np.maximum(var, 0))
        t = mean / (sd / np.sqrt(cnt))
    return cnt, mean, t
