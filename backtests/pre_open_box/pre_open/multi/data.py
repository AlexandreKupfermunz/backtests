"""
Bars of one market in NEW YORK time, prices in ticks.

Time zones were CHECKED in multi/m01_timezones.py (results/multi/test0_timezones.csv):
the CME reopen at 18:00 New York lands at 18:00 on 99-100 % of reopens only with the zones below,
including the weeks where the US and the EU change clocks on different dates.

Several files per market (NQ, ES): each Globex trading day comes from ONE file. The first file of the
priority list whose day is complete (first bar by 18:15 NY the evening before, last bar at 15:59 NY or later)
is used; if no file is complete that day (holidays, early closes), the first file that has the day.
  NQ: NQ_4R, NQ_4R_test, NQ_1min (as pre_open/data/merge.py)
  ES: ES_1R (1 tick), then ES_4R (4 ticks) for the days missing in ES_1R
      (holes 2025-06-02 -> 2025-09-12 and 2025-10-24 -> 2026-03-13 in ES_1R, found in test 0).

BAD_INTERVALS (New York time) are data errors found in test 0. A session day whose window touches one is dropped.
"""
import os

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from pre_open.multi.raw_files import RAW_DIR, load_raw

FILE_TIMEZONE = {
    "ES_1R": "Europe/Brussels",
    "GC_1R": "Europe/Brussels",
    "BTC_1R": "Europe/Brussels",
    "CL_1R": "Europe/Brussels",
    "6E_1R": "Europe/Brussels",
    "RTY_1R": "Europe/Brussels",
    "ES_4R": "America/New_York",
    "NQ_4R": "Europe/Brussels",
    "NQ_4R_test": "America/New_York",
    "NQ_1min": "Europe/Brussels",
}

# market -> files in priority order (a Globex day is taken from the first file that has it)
MARKET_FILES = {
    "NQ": ["NQ_4R", "NQ_4R_test", "NQ_1min"],
    "ES": ["ES_1R", "ES_4R"],
    "RTY": ["RTY_1R"],
    "GC": ["GC_1R"],
    "CL": ["CL_1R"],
    "6E": ["6E_1R"],
    "BTC": ["BTC_1R"],
}

# market -> list of (start, end, reason), New York time
BAD_INTERVALS = {
    "NQ": [("2024-12-16 09:00", "2024-12-16 16:00",
            "NQ_1min: contract roll (not back-adjusted) at 15:15 NY, jump of 296 points"),
           ("2026-08-02 18:00", "2026-09-11 17:00",
            "NQ_4R_test: December contract thinly traded before the roll (300 to 3000 contracts per NY session "
            "instead of ~400 000)")],
}

NY_TZ = "America/New_York"
HOUR_NS = 3600 * 1_000_000_000
DAY_NS = 24 * HOUR_NS
GLOBEX_SHIFT_NS = 6 * HOUR_NS   # 18:00 NY -> next trading date


def file_clock_to_ny(ts_ns, tz):
    """
    Convert file-clock timestamps (sorted) to New York wall clock, in place when possible.
    The offset only changes on whole hours, so it is computed once per hour segment (low memory).
    Bars in an hour that does not exist or is repeated (clock change, Sunday night) get -1 (dropped).
    """
    if tz == NY_TZ:
        return ts_ns
    hour_key = ts_ns // HOUR_NS
    starts = np.concatenate([[0], np.flatnonzero(np.diff(hour_key)) + 1])
    lengths = np.diff(np.concatenate([starts, [len(ts_ns)]]))
    seg_hours = hour_key[starts]
    del hour_key
    local = pd.DatetimeIndex((seg_hours * HOUR_NS).astype("datetime64[ns]"))
    aware = local.tz_localize(tz, ambiguous="NaT", nonexistent="NaT")
    ny = aware.tz_convert(NY_TZ).tz_localize(None)
    bad_seg = np.asarray(pd.isna(ny))
    seg_off = np.where(bad_seg, 0, ny.values.astype("datetime64[ns]").astype(np.int64) - seg_hours * HOUR_NS)
    ts_ns = ts_ns + np.repeat(seg_off, lengths)
    if bad_seg.any():
        ts_ns[np.repeat(bad_seg, lengths)] = -1
    return ts_ns


def trade_date_ns(ts_ny_ns):
    return ((ts_ny_ns + GLOBEX_SHIFT_NS) // DAY_NS) * DAY_NS


def ny_path(market_key):
    return os.path.join(RAW_DIR, market_key + "_ny.parquet")


def _day_table(ts):
    td = trade_date_ns(ts)
    starts = np.concatenate([[0], np.flatnonzero(np.diff(td)) + 1])
    ends = np.concatenate([starts[1:], [len(ts)]]) - 1
    days = td[starts]
    first_ok = ts[starts] <= days - 6 * HOUR_NS + 15 * 60 * 1_000_000_000
    last_ok = ts[ends] >= days + 16 * HOUR_NS - 60 * 1_000_000_000
    return days, first_ok & last_ok


def build_ny_bars(market_key):
    files = MARKET_FILES[market_key]
    stamps = []
    for name in files:
        table = pq.read_table(os.path.join(RAW_DIR, "raw_" + name + ".parquet"), columns=["ts"])
        ts = file_clock_to_ny(table.column("ts").to_numpy().astype(np.int64), FILE_TIMEZONE[name])
        ts = ts[ts >= 0]
        stamps.append(_day_table(ts))
        del ts, table
    all_days = np.unique(np.concatenate([d for d, _ in stamps]))
    chosen = np.full(len(all_days), -1, dtype=np.int64)
    for code in range(len(files)):
        days, complete = stamps[code]
        pos = np.searchsorted(all_days, days[complete])
        pos = pos[chosen[pos] < 0]
        chosen[pos] = code
    for code in range(len(files)):
        days, _ = stamps[code]
        pos = np.searchsorted(all_days, days)
        pos = pos[chosen[pos] < 0]
        chosen[pos] = code

    cols = {"ts": [], "o": [], "h": [], "l": [], "c": [], "v": [], "src": []}
    for code, name in enumerate(files):
        table = pq.read_table(os.path.join(RAW_DIR, "raw_" + name + ".parquet"))
        ts = file_clock_to_ny(table.column("ts").to_numpy().astype(np.int64), FILE_TIMEZONE[name])
        td = trade_date_ns(ts)
        mine = all_days[chosen == code]
        keep = (ts >= 0) & np.isin(td, mine)
        all_kept = bool(keep.all())
        for col in ["o", "h", "l", "c", "v"]:
            x = table.column(col).to_numpy()
            if not all_kept:
                x = x[keep]
            cols[col].append(x)
        if not all_kept:
            ts = ts[keep]
        cols["ts"].append(ts)
        cols["src"].append(np.full(len(ts), code, dtype=np.int8))
        del table, td, keep
    out = {}
    for col in cols:
        if len(cols[col]) == 1:
            out[col] = cols[col][0]
        else:
            out[col] = np.concatenate(cols[col])
    del cols
    if np.any(np.diff(out["ts"]) < 0):
        order = np.argsort(out["ts"], kind="stable")
        for col in out:
            out[col] = out[col][order]
    pq.write_table(pa.table(out), ny_path(market_key), compression="zstd")
    return out


def bad_interval_ns(market_key):
    out = []
    for a, b, _ in BAD_INTERVALS.get(market_key, []):
        out.append((pd.Timestamp(a).value, pd.Timestamp(b).value))
    return out


def load_ny_bars(market_key, rebuild=False):
    """dict of numpy arrays: ts (int64 ns NY), o h l c (int32 ticks), v, src."""
    path = ny_path(market_key)
    if rebuild or (not os.path.exists(path)):
        return build_ny_bars(market_key)
    table = pq.read_table(path)
    out = {}
    for name in table.column_names:
        out[name] = table.column(name).to_numpy()
    return out


class MarketArrays:
    """
    Numpy arrays used by the engines. Prices in ticks, float32 (exact for whole numbers below 16 million,
    halves the memory for the 25 million gold bars). Profits are computed in float64 inside the engines.
    """

    def __init__(self, market_key, rebuild=False):
        bars = load_ny_bars(market_key, rebuild)
        self.key = market_key
        self.ts = bars["ts"].astype(np.int64)
        self.o = bars["o"].astype(np.float32)
        self.h = bars["h"].astype(np.float32)
        self.l = bars["l"].astype(np.float32)
        self.c = bars["c"].astype(np.float32)
        self.v = bars["v"].astype(np.int32)
        self.src = bars["src"].astype(np.int8)
        del bars
