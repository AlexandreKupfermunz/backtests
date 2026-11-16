"""
Load the Sierra Chart range bar export (NQ_4R.txt).

Steps:
1. Read the text file and give the columns simple names.
2. Build a timestamp from Date + Time (Brussels time).
3. Convert it to New York wall-clock time.
4. Add helper columns: trading day, minute of day, delta.
5. Save a parquet cache so the next runs are fast.
"""
import os

import numpy as np
import pandas as pd


# Sierra Chart column names (lower case, no spaces) -> our names
COLUMN_NAMES = {
    "date": "date",
    "time": "time",
    "open": "open",
    "high": "high",
    "low": "low",
    "last": "close",
    "close": "close",
    "volume": "volume",
    "numberoftrades": "trades",
    "#oftrades": "trades",
    "trades": "trades",
    "bidvolume": "bid_volume",
    "askvolume": "ask_volume",
}

DATETIME_FORMATS = [
    "%Y/%m/%d %H:%M:%S.%f",
    "%Y/%m/%d %H:%M:%S",
    "%Y-%m-%d %H:%M:%S.%f",
    "%Y-%m-%d %H:%M:%S",
    "%d/%m/%Y %H:%M:%S.%f",
    "%d/%m/%Y %H:%M:%S",
]


def _clean_column_name(raw_name):
    key = raw_name.strip().lower().replace(" ", "").replace("_", "")
    if key in COLUMN_NAMES:
        return COLUMN_NAMES[key]
    return key


def _parse_datetime(text):
    """Try the usual Sierra formats first (fast). Fall back to a slow parser."""
    for fmt in DATETIME_FORMATS:
        try:
            return pd.to_datetime(text, format=fmt)
        except (ValueError, TypeError):
            continue
    return pd.to_datetime(text, format="mixed")


def _brussels_to_new_york(local_times, data_tz, exchange_tz):
    """Brussels wall clock -> New York wall clock (both without tz info)."""
    try:
        aware = local_times.dt.tz_localize(data_tz, ambiguous="infer", nonexistent="shift_forward")
    except Exception:
        # 'infer' fails when the repeated autumn hour has no bars.
        # Those bars are at 02:00-03:00 Brussels, far from the strategy window.
        aware = local_times.dt.tz_localize(data_tz, ambiguous="NaT", nonexistent="shift_forward")
    ny = aware.dt.tz_convert(exchange_tz)
    return ny.dt.tz_localize(None)


def read_sierra_file(path, data_tz, exchange_tz, session_start_hour):
    raw = pd.read_csv(path, skipinitialspace=True)
    raw.columns = [_clean_column_name(c) for c in raw.columns]
    raw["date"] = raw["date"].astype(str)
    raw["time"] = raw["time"].astype(str)

    needed = ["date", "time", "open", "high", "low", "close", "volume"]
    for col in needed:
        if col not in raw.columns:
            raise ValueError("Column '" + col + "' not found. Columns are: " + str(list(raw.columns)))

    # Sierra writes "23:00:00" when the milliseconds are 0 and "23:00:00.131" otherwise.
    # Give every row the same shape so one fast format works for all of them.
    time_text = raw["time"].str.strip()
    has_fraction = time_text.str.contains(".", regex=False)
    time_text = time_text.where(has_fraction, time_text + ".000")
    text = raw["date"].str.strip() + " " + time_text
    local_time = _parse_datetime(text)

    bars = pd.DataFrame()
    bars["ts_local"] = local_time
    bars["ts_ny"] = _brussels_to_new_york(local_time, data_tz, exchange_tz)
    for col in ["open", "high", "low", "close", "volume"]:
        bars[col] = raw[col].astype(np.float64)

    if "bid_volume" in raw.columns and "ask_volume" in raw.columns:
        bars["bid_volume"] = raw["bid_volume"].astype(np.float64)
        bars["ask_volume"] = raw["ask_volume"].astype(np.float64)
    else:
        print("WARNING: no BidVolume/AskVolume columns. Delta filters will be empty.")
        bars["bid_volume"] = np.nan
        bars["ask_volume"] = np.nan

    bars = bars.dropna(subset=["ts_ny"])
    bars = bars.sort_values("ts_ny", kind="stable").reset_index(drop=True)
    return add_helper_columns(bars, session_start_hour)


def add_helper_columns(bars, session_start_hour):
    """Trading day, minute of day and delta. All in New York time."""
    # Force nanosecond resolution so every time array uses the same unit.
    bars["ts_ny"] = bars["ts_ny"].astype("datetime64[ns]")
    ts = bars["ts_ny"]
    # A Globex day starts at 18:00 NY. Shift by (24 - 18) hours so that
    # Sunday 18:00 -> Monday, Monday 18:00 -> Tuesday, and so on.
    shift = pd.Timedelta(hours=24 - session_start_hour)
    bars["trade_date"] = (ts + shift).dt.normalize()
    bars["minute"] = (ts.dt.hour * 60 + ts.dt.minute).astype(np.int32)
    bars["second_of_day"] = (ts.dt.hour * 3600 + ts.dt.minute * 60 + ts.dt.second).astype(np.int32)
    bars["delta"] = bars["ask_volume"] - bars["bid_volume"]
    return bars


def load_bars(data_file, cache_file, data_tz, exchange_tz, session_start_hour, rebuild=False):
    """Load from the parquet cache when it is newer than the text file."""
    use_cache = False
    if os.path.exists(cache_file) and not rebuild:
        if not os.path.exists(data_file):
            use_cache = True
        elif os.path.getmtime(cache_file) >= os.path.getmtime(data_file):
            use_cache = True

    if use_cache:
        return pd.read_parquet(cache_file)

    print("Reading " + data_file + " (first run can take a minute)...")
    bars = read_sierra_file(data_file, data_tz, exchange_tz, session_start_hour)
    os.makedirs(os.path.dirname(cache_file), exist_ok=True)
    bars.to_parquet(cache_file, index=False)
    return bars
