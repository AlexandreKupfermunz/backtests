"""
Range bars with bid / ask volume (New York time, prices in ticks), cut to the day session.
"""
import os

import numpy as np
import pyarrow.parquet as pq

import config

DAY_NS = 86_400 * 1_000_000_000
MIN_NS = 60 * 1_000_000_000
COLS = ["ts", "o", "h", "l", "c", "bv", "av"]


def minute_of_day(ts):
    return (ts % DAY_NS) // MIN_NS


def load_session_bars(market):
    """Bars that START between SESSION_START and SESSION_END (New York), all days. Dict of arrays."""
    path = os.path.join(config.DATA, config.MARKETS[market][0])
    pf = pq.ParquetFile(path)
    parts = {c: [] for c in COLS}
    for g in range(pf.num_row_groups):
        t = pf.read_row_group(g, columns=COLS)
        ts = t.column("ts").to_numpy()
        mod = minute_of_day(ts)
        keep = (mod >= config.SESSION_START) & (mod < config.SESSION_END) & (ts > 0)
        for c in COLS:
            parts[c].append(t.column(c).to_numpy()[keep])
    out = {c: np.concatenate(parts[c]) for c in COLS}
    order = np.argsort(out["ts"], kind="stable")
    for c in COLS:
        out[c] = out[c][order]
    return out


def good_days(ts):
    """
    Days kept: weekday, first bar at or before 08:05, last bar at or after 15:50, and no hole of more
    than 30 minutes between two bars from 08:00 to 15:55 (drops holidays and half days).
    Returns a sorted array of day numbers (ts // DAY_NS).
    """
    day = ts // DAY_NS
    mod = minute_of_day(ts)
    keep_days = []
    bounds = np.flatnonzero(np.diff(day)) + 1
    starts = np.concatenate([[0], bounds])
    ends = np.concatenate([bounds, [len(ts)]])
    for a, b in zip(starts, ends):
        d = day[a]
        weekday = (d + 3) % 7          # 1970-01-01 was a Thursday -> 0 = Monday
        if weekday >= 5:
            continue
        m = mod[a:b]
        inside = (m >= 8 * 60) & (m < config.FLAT)
        if not inside.any():
            continue
        if m[inside][0] > 8 * 60 + 5:
            continue
        if m[-1] < 15 * 60 + 50:
            continue
        tt = ts[a:b][inside]
        if len(tt) > 1:
            if np.diff(tt).max() > 30 * MIN_NS:
                continue
        keep_days.append(d)
    return np.array(keep_days, dtype=np.int64)


def day_number(date_str):
    return int(np.datetime64(date_str, "D").astype(np.int64))


def period_of_days(days):
    """0 = discovery, 1 = validation, 2 = hold-out, -1 = outside."""
    out = np.full(len(days), -1, np.int8)
    for code, (a, b) in enumerate([config.DISCOVERY, config.VALIDATION, config.HOLDOUT]):
        sel = (days >= day_number(a)) & (days <= day_number(b))
        out[sel] = code
    return out
