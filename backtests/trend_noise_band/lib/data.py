"""
Build 5-minute bars (New York time) from Sierra Chart 1-second exports.

The raw file is read in chunks so it fits in memory.
Bars are labelled by their START time (a bar 09:35 covers 09:35:00-09:39:59).
"""
import numpy as np
import pandas as pd


def _parse_seconds(time_values):
    """'HH:MM:SS' strings -> seconds since midnight (fast, numpy only)."""
    raw = np.array(time_values, dtype="S8").view(np.uint8).reshape(-1, 8).astype(np.int32) - 48
    hours = raw[:, 0] * 10 + raw[:, 1]
    minutes = raw[:, 3] * 10 + raw[:, 4]
    seconds = raw[:, 6] * 10 + raw[:, 7]
    return hours * 3600 + minutes * 60 + seconds


def _aggregate_chunk(chunk, bar_seconds, date_cache):
    """One chunk of 1-second rows -> partial bars (naive source time)."""
    dates = chunk["Date"].to_numpy()
    unique_dates = pd.unique(dates)
    for d in unique_dates:
        if d not in date_cache:
            date_cache[d] = pd.Timestamp(d.replace("/", "-")).value // 10**9
    day_start = np.array([date_cache[d] for d in dates], dtype=np.int64)

    secs = _parse_seconds(chunk["Time"].to_numpy())
    key = day_start + (secs // bar_seconds) * bar_seconds

    # Rows are in time order, so a new bar starts where the key changes.
    change = np.flatnonzero(np.diff(key)) + 1
    starts = np.concatenate(([0], change))
    ends = np.concatenate((change, [len(key)])) - 1

    o = chunk["Open"].to_numpy(dtype=np.float64)
    h = chunk["High"].to_numpy(dtype=np.float64)
    l = chunk["Low"].to_numpy(dtype=np.float64)
    c = chunk["Last"].to_numpy(dtype=np.float64)
    v = chunk["Volume"].to_numpy(dtype=np.float64)

    out = pd.DataFrame({
        "key": key[starts],
        "open": o[starts],
        "high": np.maximum.reduceat(h, starts),
        "low": np.minimum.reduceat(l, starts),
        "close": c[ends],
        "volume": np.add.reduceat(v, starts),
    })
    return out


def build_bars(raw_path, source_tz, target_tz, bar_minutes=5, chunk_rows=2_000_000):
    bar_seconds = bar_minutes * 60
    date_cache = {}
    parts = []
    reader = pd.read_csv(
        raw_path,
        usecols=["Date", "Time", "Open", "High", "Low", "Last", "Volume"],
        dtype={"Date": str, "Time": str},
        skipinitialspace=True,
        chunksize=chunk_rows,
    )
    for chunk in reader:
        parts.append(_aggregate_chunk(chunk, bar_seconds, date_cache))

    partial = pd.concat(parts, ignore_index=True)
    # A bar can be split between two chunks: merge the pieces.
    bars = partial.groupby("key", sort=True).agg(
        open=("open", "first"),
        high=("high", "max"),
        low=("low", "min"),
        close=("close", "last"),
        volume=("volume", "sum"),
    )

    naive = pd.to_datetime(bars.index.to_numpy(), unit="s")
    local = naive.tz_localize(source_tz, ambiguous="NaT", nonexistent="NaT")
    keep = ~local.isna()
    bars = bars[keep]
    ny = local[keep].tz_convert(target_tz).tz_localize(None)
    bars.index = pd.DatetimeIndex(ny, name="start")
    bars = bars[~bars.index.duplicated(keep="first")].sort_index()
    return bars


def volume_profile_check(bars):
    """
    Average volume by time of day (New York) on weekdays.
    If the time zone is right, the biggest jump is at 09:30.
    """
    tod = bars.index.strftime("%H:%M")
    profile = bars.groupby(tod)["volume"].mean()
    jump = profile / profile.shift(1)
    return profile, jump.idxmax(), float(jump.max())
