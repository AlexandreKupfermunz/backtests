"""
Step n03: time zone of the new file (same two checks as multi/m01_timezones.py).

1. CME reopen at 18:00 New York: share of reopens that land at 18:00 NY under each candidate zone,
   also in the weeks where the US and EU clock changes differ.
2. Volume jump at the 09:30 NY open (5 min after / 5 min before), Brussels vs New York reading.
Output: results/nq_fresh/timezone.csv
"""
import os

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import _paths
from m01_timezones import reopen_check, CANDIDATES
from pre_open.multi.data import file_clock_to_ny

MIN = 60 * 1_000_000_000
DAY = 1440 * MIN


def open_jump(ts_file_clock, volume, tz):
    ny = file_clock_to_ny(ts_file_clock.copy(), tz)
    good = ny >= 0
    ny = ny[good]
    vol = volume[good].astype(np.float64)
    days = np.unique(ny // DAY) * DAY
    weekday = np.asarray(pd.DatetimeIndex(days.astype("datetime64[ns]")).dayofweek)
    days = days[weekday < 5]
    t_open = days + 570 * MIN
    cum = np.concatenate([[0.0], np.cumsum(vol)])
    i0 = np.searchsorted(ny, t_open - 5 * MIN)
    i1 = np.searchsorted(ny, t_open)
    i2 = np.searchsorted(ny, t_open + 5 * MIN)
    before = cum[i1] - cum[i0]
    after = cum[i2] - cum[i1]
    ok = (before + after) > 0
    ratio = after[ok] / np.maximum(before[ok], 1.0)
    return int(ok.sum()), float(np.median(ratio)), float(np.mean(ratio > 1.5))


def main():
    table = pq.read_table(_paths.RAW_FILE, columns=["ts", "v"])
    ts = table.column("ts").to_numpy().astype(np.int64)
    v = table.column("v").to_numpy()
    del table
    inversions = np.flatnonzero(np.diff(ts) < 0)
    for i in inversions:
        print("time goes backwards at row", i, [str(pd.Timestamp(x)) for x in ts[i - 1:i + 3]])
    order = np.argsort(ts, kind="stable")
    ts = ts[order]
    v = v[order]
    del order
    n_reopen, n_mismatch, share = reopen_check(ts)
    rows = []
    for tz in CANDIDATES:
        row = {"zone": tz, "reopens": n_reopen, "reopens in mismatch weeks": n_mismatch,
               "share at 18:00 NY": share[tz][0], "share at 18:00 NY, mismatch weeks": share[tz][1]}
        if tz == "Europe/Brussels" or tz == "America/New_York":
            n_days, median_ratio, share_up = open_jump(ts, v, tz)
            row["09:30 NY volume jump, median ratio"] = median_ratio
            row["09:30 NY volume jump, share of days > 1.5"] = share_up
        rows.append(row)
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(_paths.OUT, "timezone.csv"), index=False, float_format="%.3f")
    pd.set_option("display.width", 250)
    print(res.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
