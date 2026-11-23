"""
Step m05: features for every event of one market (own market + the other market on a time grid).
Output: data_cache/features_<market>.parquet  (one row per event, same order as events_<market>.npz)
        results/features_<market>_summary.csv  (share of NaN, quantiles)
Run:  python3 m05_features.py NQ     python3 m05_features.py ES
"""
import os
import sys
import time

import numpy as np
import pandas as pd

import _paths
import common as C
import data
import features

OTHER = {"NQ": "ES", "ES": "NQ"}
BLOCK_DAYS = 40


def baseline_of(market, sess):
    path = os.path.join(C.WORK, "baseline_" + market + ".npz")
    if os.path.exists(path):
        z = np.load(path)
        out = {}
        for k in z.files:
            out[k] = z[k]
        return out
    daily = features.daily_slot_medians(sess)
    base = features.rolling_baseline(daily)
    np.savez(path, **base)
    return base


def main():
    market = sys.argv[1]
    t0 = time.time()
    sess = data.load_session(market)
    base = baseline_of(market, sess)
    print("baseline", round(time.time() - t0))
    z = np.load(os.path.join(C.WORK, "events_" + market + ".npz"))
    levels = features.day_levels(sess)
    t_ev = sess["ts"][z["entry_idx"]]
    parts = []
    n_days = len(sess["day_start"])
    for d0 in range(0, n_days, BLOCK_DAYS):
        d1 = min(n_days, d0 + BLOCK_DAYS)
        s0 = int(sess["day_start"][d0])
        s1 = int(sess["day_end"][d1 - 1])
        block = {}
        for name in ["ts", "o", "h", "l", "c", "v", "nt", "bv", "av"]:
            block[name] = sess[name][s0:s1]
        block["day_start"] = sess["day_start"][d0:d1] - s0
        block["day_end"] = sess["day_end"][d0:d1] - s0
        m = (z["day"] >= d0) & (z["day"] < d1)
        ev = {"entry_idx": z["entry_idx"][m] - s0, "day": z["day"][m], "day_local": z["day"][m] - d0,
              "cusum_side": z["cusum_side"][m]}
        F_block = features.own_features(market, block, ev, base, levels)
        parts.append(pd.DataFrame({k: np.asarray(v, dtype=np.float32) for k, v in F_block.items()}))
    own = pd.concat(parts, ignore_index=True)
    print("own features", own.shape[1], round(time.time() - t0))
    del sess
    other = data.load_session(OTHER[market])
    other_base = baseline_of(OTHER[market], other)
    X = features.cross_features(OTHER[market].lower(), other, other_base, t_ev)
    del other
    print("cross features", round(time.time() - t0))
    df = pd.concat([own, pd.DataFrame({k: np.asarray(v, dtype=np.float32) for k, v in X.items()})], axis=1)
    df.insert(0, "period", z["period"])
    df.insert(0, "day", z["day"])
    df.insert(0, "t0", z["t0"])
    df.to_parquet(os.path.join(C.WORK, "features_" + market + ".parquet"), compression="zstd")
    feat = df.columns[3:]
    disc = df[df.period == 0]
    summ = pd.DataFrame({"nan_share": disc[feat].isna().mean(), "inf_share": np.isinf(disc[feat]).mean(),
                         "p01": disc[feat].quantile(0.01), "p50": disc[feat].quantile(0.5),
                         "p99": disc[feat].quantile(0.99)})
    summ.to_csv(os.path.join(C.RESULTS, "features_" + market + "_summary.csv"))
    print(summ.round(3).to_string())
    print(market, "rows", len(df), "features", len(feat), "seconds", round(time.time() - t0))


if __name__ == "__main__":
    main()
