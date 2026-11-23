"""
Loading bars and selecting the trading days.

A "session" file holds, for the kept days only, the bars from 02:30 to 15:55 (New York),
as plain numpy arrays, plus where each day starts and ends.
"""
import os

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import common as C

COLUMNS = ["ts", "o", "h", "l", "c", "v", "nt", "bv", "av"]


def session_file(market):
    return os.path.join(C.WORK, "session_" + market + ".npz")


def days_file(market):
    return os.path.join(C.RESULTS, "days_" + market + ".csv")


def load_raw(market):
    table = pq.read_table(C.BARS_FILE[market], columns=COLUMNS)
    out = {}
    for name in COLUMNS:
        out[name] = table[name].to_numpy()
    return out


def period_of(day_str):
    if day_str < C.DISCOVERY[0]:
        return "before"
    if day_str <= C.DISCOVERY[1]:
        return "discovery"
    if day_str <= C.VALIDATION[1]:
        return "validation"
    return "holdout"


def build_session(market):
    """Day filter + session arrays. Returns the days table."""
    raw = load_raw(market)
    ts = raw["ts"]
    day_ns = (ts // C.DAY) * C.DAY
    tod = ts - day_ns
    in_window = (tod >= C.LOOKBACK_START) & (tod < C.FLAT)
    idx = np.flatnonzero(in_window)
    ts_w = ts[idx]
    day_w = day_ns[idx]
    tod_w = tod[idx]

    starts = np.concatenate([[0], np.flatnonzero(np.diff(day_w)) + 1])
    ends = np.concatenate([starts[1:], [len(day_w)]])
    rows = []
    keep_mask = np.zeros(len(idx), dtype=bool)
    for s, e in zip(starts, ends):
        d = pd.Timestamp(day_w[s])
        day_str = d.strftime("%Y-%m-%d")
        weekday = d.dayofweek
        t = tod_w[s:e]
        core = (t >= 3 * C.HOUR)
        core_ts = ts_w[s:e][core]
        if len(core_ts) > 1:
            gaps = np.diff(core_ts)
            max_gap = int(gaps.max())
            first_core = int(t[core][0])
        else:
            max_gap = int(C.DAY)
            first_core = int(C.DAY)
        last_bar = int(t[-1])
        reason = "kept"
        if weekday >= 5:
            reason = "weekend"
        elif last_bar < C.DAY_MIN_LAST_BAR:
            reason = "ends_early"
        elif first_core > 3 * C.HOUR + 5 * C.MIN:
            reason = "starts_late"
        elif max_gap > C.DAY_MAX_GAP:
            reason = "hole"
        if reason == "kept":
            keep_mask[s:e] = True
        rows.append({"day": day_str, "period": period_of(day_str), "weekday": weekday, "bars": e - s,
                     "volume": int(raw["v"][idx[s:e]].sum()),
                     "last_bar": str(pd.Timedelta(last_bar, unit="ns"))[7:12],
                     "max_gap_min": round(max_gap / C.MIN, 1), "reason": reason})
    days = pd.DataFrame(rows)

    keep_idx = idx[keep_mask]
    arrays = {}
    for name in COLUMNS:
        arrays[name] = raw[name][keep_idx]
    del raw
    k_day = (arrays["ts"] // C.DAY) * C.DAY
    d_starts = np.concatenate([[0], np.flatnonzero(np.diff(k_day)) + 1])
    d_ends = np.concatenate([d_starts[1:], [len(k_day)]])
    arrays["day_start"] = d_starts.astype(np.int64)
    arrays["day_end"] = d_ends.astype(np.int64)
    arrays["day_ns"] = k_day[d_starts]
    np.savez(session_file(market), **arrays)
    days.to_csv(days_file(market), index=False)
    return days


def load_session(market):
    z = np.load(session_file(market))
    out = {}
    for name in z.files:
        out[name] = z[name]
    return out
