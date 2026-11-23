"""
Step m12b (amendment 1, for information): does the model RANK the events well?
For each of the 8 models: realized gross ticks of that side by decile of prediction (rank inside
each test block), and for the top 1 % / top 0.1 % with thresholds taken from the previous test
blocks only (so blocks 3..6). Daily means first, then mean over days.
Output: results/calibration_<market>.csv
"""
import os
import sys

import numpy as np
import pandas as pd

import _paths
import common as C

NAMES = ["T1_long", "T1_short", "T2_long", "T2_short", "T3_long", "T3_short", "T4_long", "T4_short"]


def day_mean(y, day):
    s = pd.Series(y).groupby(day).mean()
    return s.mean(), s.mean() / s.std(ddof=1) * np.sqrt(len(s)) if len(s) > 1 else np.nan, len(s)


def main():
    rows = []
    for market in sys.argv[1:]:
        oof = dict(np.load(os.path.join(C.WORK, "oof_" + market + C.SUFFIX + ".npz")))
        F = pd.read_parquet(os.path.join(C.WORK, "features_" + market + ".parquet"), columns=["period"])
        disc = (F.period == 0).values
        gross = np.load(os.path.join(C.WORK, "labels_" + market + C.SUFFIX + ".npz"))["gross"][:, disc, :]
        block = oof["block"]
        day = oof["day"]
        for i, name in enumerate(NAMES):
            k = int(oof["target_ids"][i // 2])
            side = i % 2
            y = gross[side, :, k].astype(float)
            p = oof["pred"][i]
            te = block >= 1
            # deciles inside each block
            q = np.full(len(p), -1)
            for b in range(1, 6):
                m = block == b
                q[m] = pd.qcut(pd.Series(p[m]).rank(method="first"), 10, labels=False).values
            for d in range(10):
                m = te & (q == d)
                mu, t, nd = day_mean(y[m], day[m])
                rows.append({"market": market, "model": name, "group": "decile " + str(d + 1), "events": int(m.sum()),
                             "pred_mean": round(float(p[m].mean()), 2), "realized_gross": round(mu, 2), "t": round(t, 2)})
            for top in [0.01, 0.001]:
                sel = np.zeros(len(p), dtype=bool)
                for b in range(2, 6):
                    prev = p[(block >= 1) & (block < b)]
                    thr = np.quantile(prev, 1 - top)
                    sel |= (block == b) & (p > thr)
                mu, t, nd = day_mean(y[sel], day[sel])
                rows.append({"market": market, "model": name, "group": "top " + str(top * 100) + " %", "events": int(sel.sum()),
                             "pred_mean": round(float(p[sel].mean()), 2), "realized_gross": round(mu, 2), "t": round(t, 2)})
            # all events of that side (reference)
            mu, t, nd = day_mean(y[te], day[te])
            rows.append({"market": market, "model": name, "group": "all", "events": int(te.sum()),
                         "pred_mean": round(float(p[te].mean()), 2), "realized_gross": round(mu, 2), "t": round(t, 2)})
    df = pd.DataFrame(rows)
    out = os.path.join(C.RESULTS, "calibration_" + "_".join(sys.argv[1:]) + C.SUFFIX + ".csv")
    df.to_csv(out, index=False)
    piv = df.pivot_table(index=["market", "model"], columns="group", values="realized_gross", sort=False)
    cols = ["all", "decile 1", "decile 5", "decile 10", "top 1.0 %", "top 0.1 %"]
    print(piv[cols].to_string())


if __name__ == "__main__":
    main()
