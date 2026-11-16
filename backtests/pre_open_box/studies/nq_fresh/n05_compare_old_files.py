"""
Step n05: new file vs the bars of the old chain (data_cache/multi/NQ_ny.parquet), day by day.

- same contract? RTH volume ratio new / old (1.00 = same contract; ~500 = the old file was on December)
- price level: close at 15:55 NY, new - old. A constant difference that changes only at the rolls
  = back-adjusted continuous contract (no effect on R: box, entry, stop and target move together).
Needs n04 (results/nq_fresh/days_quality.csv).
Outputs: results/nq_fresh/compare_old_days.csv, compare_old_months.csv
"""
import gc
import os

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import _paths
from pre_open.multi.data import trade_date_ns

MIN = 60 * 1_000_000_000
OLD_FILES = {0: "NQ_4R", 1: "NQ_4R_test", 2: "NQ_1min"}


def old_days():
    table = pq.read_table(_paths.OLD_NY_FILE, columns=["ts", "c", "v", "src"])
    ts = table.column("ts").to_numpy().astype(np.int64)
    c = table.column("c").to_numpy()
    v = table.column("v").to_numpy()
    src = table.column("src").to_numpy()
    del table
    gc.collect()
    td = trade_date_ns(ts)
    starts = np.concatenate([[0], np.flatnonzero(np.diff(td)) + 1])
    ends = np.concatenate([starts[1:], [len(ts)]])
    cum_v = np.concatenate([[0], np.cumsum(v.astype(np.int64))])
    rows = []
    for s, e in zip(starts, ends):
        d = td[s]
        seg = ts[s:e]
        r0 = np.searchsorted(seg, d + 570 * MIN) + s
        r1 = np.searchsorted(seg, d + 960 * MIN) + s
        w1 = np.searchsorted(seg, d + 955 * MIN) + s
        rows.append({"trade_date": str(pd.Timestamp(d).date()), "old_file": OLD_FILES[int(src[s])],
                     "old_vol_rth": int(cum_v[r1] - cum_v[r0]), "old_close_1555": c[max(w1 - 1, s)] * 0.25})
    return pd.DataFrame(rows)


def file_list(names):
    return ",".join(sorted(set(names.dropna())))


def main():
    new = pd.read_csv(os.path.join(_paths.OUT, "days_quality.csv"))
    new["trade_date"] = new["trade_date"].astype(str)
    old = old_days()
    m = new.merge(old, on="trade_date", how="outer")
    m["date"] = pd.to_datetime(m["trade_date"])
    m = m[np.asarray(m["date"].dt.dayofweek < 5)].sort_values("date")
    m["diff_close_1555"] = m["close_1555"] - m["old_close_1555"]
    m["volume_ratio_new_old"] = m["vol_rth"] / m["old_vol_rth"].replace(0, np.nan)
    m["month"] = m["date"].dt.to_period("M")
    m.drop(columns=["date"]).to_csv(os.path.join(_paths.OUT, "compare_old_days.csv"), index=False)
    months = m.groupby("month").agg(new_days=("close_1555", "count"), old_days=("old_close_1555", "count"),
                                    old_files=("old_file", file_list),
                                    median_diff=("diff_close_1555", "median"),
                                    min_diff=("diff_close_1555", "min"), max_diff=("diff_close_1555", "max"),
                                    median_volume_ratio=("volume_ratio_new_old", "median"))
    months.to_csv(os.path.join(_paths.OUT, "compare_old_months.csv"))
    pd.set_option("display.width", 250)
    print(months.to_string())


if __name__ == "__main__":
    main()
