"""
Step n04: data quality per Globex day (New York time) and the biggest jumps between two bars.

Per day: bars, total volume, RTH volume (09:30-16:00 NY: the front month has ~400 000 contracts),
largest gap between bars from 09:00 to 15:55 NY, close at 15:55 NY.
Jumps: |open - previous close| between two consecutive range bars (a roll that is not adjusted shows up here).
Outputs: results/nq_fresh/days_quality.csv, months_quality.csv, top_jumps.csv
"""
import os

import numpy as np
import pandas as pd

import _paths
import config
from fresh_arrays import FreshArrays
from pre_open.multi.data import trade_date_ns

MIN = 60 * 1_000_000_000


def main():
    a = FreshArrays()
    ts = a.ts
    td = trade_date_ns(ts)
    starts = np.concatenate([[0], np.flatnonzero(np.diff(td)) + 1])
    ends = np.concatenate([starts[1:], [len(ts)]])
    cum_v = np.concatenate([[0], np.cumsum(a.v.astype(np.int64))])
    rows = []
    for s, e in zip(starts, ends):
        d = td[s]
        seg = ts[s:e]
        r0 = np.searchsorted(seg, d + 570 * MIN) + s
        r1 = np.searchsorted(seg, d + 960 * MIN) + s
        w0 = np.searchsorted(seg, d + 540 * MIN) + s
        w1 = np.searchsorted(seg, d + 955 * MIN) + s
        if w1 > w0:
            max_gap = np.max(np.diff(ts[max(w0 - 1, s):w1 + 1])) / MIN
        else:
            max_gap = np.nan
        rows.append({"trade_date": str(pd.Timestamp(d).date()), "bars": int(e - s),
                     "vol_total": int(cum_v[e] - cum_v[s]), "vol_rth": int(cum_v[r1] - cum_v[r0]),
                     "first_bar": pd.Timestamp(ts[s]), "last_bar": pd.Timestamp(ts[e - 1]),
                     "max_gap_0900_1555_min": max_gap, "close_1555": float(a.c[max(w1 - 1, s)]) * 0.25})
    days = pd.DataFrame(rows)
    days.to_csv(os.path.join(_paths.OUT, "days_quality.csv"), index=False)

    dates = pd.to_datetime(days["trade_date"])
    weekdays = days[np.asarray(dates.dt.dayofweek < 5)].copy()
    weekdays["month"] = pd.to_datetime(weekdays["trade_date"]).dt.to_period("M")
    months = weekdays.groupby("month").agg(days=("bars", "size"), median_rth_volume=("vol_rth", "median"),
                                           min_rth_volume=("vol_rth", "min"), median_bars=("bars", "median"),
                                           max_gap_min=("max_gap_0900_1555_min", "max"))
    months.to_csv(os.path.join(_paths.OUT, "months_quality.csv"))

    all_weekdays = pd.bdate_range(dates.min(), dates.max())
    have = set(dates)
    missing = []
    for d in all_weekdays:
        if d not in have:
            missing.append(str(d.date()))
    not_holiday = []
    for d in missing:
        if d not in config.NYSE_HOLIDAYS:
            not_holiday.append(d)

    jump = np.abs(a.o[1:].astype(np.float64) - a.c[:-1].astype(np.float64)) * 0.25
    top = np.sort(np.argsort(jump)[::-1][:40])
    jumps = pd.DataFrame({"time_ny": pd.DatetimeIndex(ts[top + 1].astype("datetime64[ns]")),
                          "jump_points": jump[top], "gap_seconds": (ts[top + 1] - ts[top]) / 1e9,
                          "prev_close": a.c[top] * 0.25, "open": a.o[top + 1] * 0.25})
    jumps.to_csv(os.path.join(_paths.OUT, "top_jumps.csv"), index=False)

    pd.set_option("display.width", 250)
    print(months.to_string())
    print("missing weekdays:", missing)
    print("missing weekdays that are not NYSE holidays:", not_holiday)
    print(jumps.to_string(index=False))


if __name__ == "__main__":
    main()
