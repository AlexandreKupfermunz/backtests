"""
Step m07 (descriptive): after a candle with many imbalances and a fast price, does the price keep going ?

Move from the signal candle close to the close N candles later (N = 1, 5, 15), in the direction of the event,
in points, before costs. Compared with every candle of 11:00-14:00 (the drift). Discovery and validation.
Output: results/forward_moves.csv
"""
import json
import os

import numpy as np
import pandas as pd

import _mpaths
import _paths
from f05_outcomes import load_candles

HORIZONS = [1, 5, 15]


def main():
    cd = load_candles()
    mc = np.load(os.path.join(_mpaths.M_WORK, "midday_candles.npz"))
    thr = json.load(open(os.path.join(_mpaths.M_OUT, "thresholds.json")))
    days = pd.DatetimeIndex(cd["days_ns"].astype("datetime64[ns]"))
    d = mc["d"]
    k = mc["k"]
    closes = cd["base"][:, :, 4]
    fwd = {}
    for n in HORIZONS:
        x = np.full(len(d), np.nan)
        ok = k + n < closes.shape[1]
        x[ok] = (closes[d[ok], k[ok] + n] - closes[d[ok], k[ok]]) * 0.25
        fwd[n] = x
    groups = [
        ("all candles (drift)", None),
        ("imbalances 1 tick >= %d (5 %% of the candles)" % thr["imb1_3"][2], [("imb1_3", thr["imb1_3"][2])]),
        ("imbalances 1 tick >= %d (2 %%)" % thr["imb1_3"][3], [("imb1_3", thr["imb1_3"][3])]),
        ("imbalances 1 tick >= %d + corps >= %.2f ATR" % (thr["imb1_3"][2], thr["body"][1]),
         [("imb1_3", thr["imb1_3"][2]), ("body", thr["body"][1])]),
        ("imbalances 1 tick >= %d + corps >= %.2f ATR" % (thr["imb1_3"][3], thr["body"][2]),
         [("imb1_3", thr["imb1_3"][3]), ("body", thr["body"][2])]),
        ("imbalances 1 point >= %d + 6 min >= %.2f ATR" % (thr["imb4_3"][3], thr["move3"][2]),
         [("imb4_3", thr["imb4_3"][3]), ("move3", thr["move3"][2])]),
        ("net 1 tick >= %d + activite >= %.2f" % (thr["net1_3"][2], thr["act"][2]),
         [("net1_3", thr["net1_3"][2]), ("act", thr["act"][2])]),
        ("delta >= %.0f %% of the volume + activity >= %.2f" % (100 * thr["dpct"][4], thr["act"][1]),
         [("dpct", thr["dpct"][4]), ("act", thr["act"][1])]),
    ]
    rows = []
    for period, rng in [("discovery", _paths.DISCOVERY), ("validation", _paths.VALIDATION)]:
        in_p = np.asarray((days[d] >= rng[0]) & (days[d] <= rng[1]))
        for event, sgn, suf in [("up", 1.0, "_up"), ("down", -1.0, "_dn")]:
            for name, conds in groups:
                ok = in_p.copy()
                if conds is not None:
                    for m, v in conds:
                        ok = ok & (mc[m + suf] >= v - 1e-9)
                r = {"period": period, "event": event, "group": name, "candles": int(ok.sum())}
                for n in HORIZONS:
                    x = sgn * fwd[n][ok]
                    x = x[np.isfinite(x)]
                    r["N%d_pts" % n] = float(x.mean()) if len(x) else np.nan
                    if len(x) > 1:
                        r["N%d_t" % n] = float(x.mean() / x.std(ddof=1) * np.sqrt(len(x)))
                rows.append(r)
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(_mpaths.M_OUT, "forward_moves.csv"), index=False, float_format="%.4f")
    pd.set_option("display.width", 250)
    print(res.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
