"""
Step p01: the box and the day window of every New York day (lib/days.py).

    run: python p01_days.py ES NQ
    out: data_cache/days_<asset>.parquet, data_cache/win_<asset>.npz, results/data_summary.csv
"""
import sys
import time

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import _paths
from days import build_days


def main():
    rows = []
    for asset in sys.argv[1:]:
        t0 = time.time()
        tab = pq.read_table(_paths.bars_file(asset)).to_pandas()
        ts = tab["ts"].values.astype(np.int64)
        days, win = build_days(ts, tab["o"].values.astype(np.int64), tab["h"].values.astype(np.int64),
                               tab["l"].values.astype(np.int64), tab["c"].values.astype(np.int64))
        periods = []
        for d in days["date"]:
            periods.append(_paths.period_of(d))
        days["period"] = periods
        days.to_parquet(_paths.WORK + "/days_%s.parquet" % asset)
        np.savez(_paths.WORK + "/win_%s.npz" % asset, **win)
        bar_w = (tab["h"] - tab["l"]).values
        for p in ["disc", "val", "hold"]:
            sub = days[days["period"] == p]
            rows.append({"asset": asset, "period": p, "days": len(sub), "first": sub["date"].min(),
                         "last": sub["date"].max(), "median_box_ticks": sub["box"].median(),
                         "median_atr20_ticks": sub["atr20"].median(),
                         "median_bars_per_day": float(np.median(sub["w1"] - sub["w0"])),
                         "median_bar_width_ticks": float(np.median(bar_w))})
        print(asset, len(days), "days", round(time.time() - t0), "s", flush=True)
    pd.DataFrame(rows).to_csv(_paths.OUT + "/data_summary.csv", index=False)
    print(pd.DataFrame(rows).to_string())


if __name__ == "__main__":
    main()
