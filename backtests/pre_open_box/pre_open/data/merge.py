"""
Merge every data file into ONE dataset, in New York time.

Priority per trading day:
1. NQ_4R.txt       (range bars, Brussels time)  2025-03 -> 2026-03
2. NQ_4R_test.txt  (range bars, NEW YORK time)  2026-08 -> 2026-11
3. NQ_1min.txt     (1 min bars, Brussels time)  only for days not in 1 or 2

Each day comes from one file only (no double counting). A "source" column
says where each bar comes from. The last day of a file is dropped if its
data stops before 16:00 New York (partial export).
"""
import os

import pandas as pd

import config
from pre_open.data.loader import load_bars


def _drop_partial_last_day(bars):
    last_day = bars["trade_date"].max()
    last_bar_time = bars.loc[bars["trade_date"] == last_day, "ts_ny"].max()
    if last_bar_time.hour < 16:
        return bars[bars["trade_date"] != last_day]
    return bars


# Only the columns the engine needs (keeps memory low: ~18 million bars in total).
KEEP_COLUMNS = ["ts_ny", "open", "high", "low", "close", "volume", "delta", "trade_date", "minute"]


def _load_slim(data_file, cache_file, data_tz):
    if not os.path.exists(cache_file):
        load_bars(data_file, cache_file, data_tz, config.EXCHANGE_TIMEZONE, config.SESSION_START_HOUR)
    return pd.read_parquet(cache_file, columns=KEEP_COLUMNS)


def load_combined_bars(rebuild=False):
    if os.path.exists(config.COMBINED_CACHE_FILE) and not rebuild:
        return pd.read_parquet(config.COMBINED_CACHE_FILE)

    main = _drop_partial_last_day(_load_slim(config.DATA_FILE, config.CACHE_FILE, config.DATA_TIMEZONE))
    main_days = set(main["trade_date"].unique())
    test = _drop_partial_last_day(_load_slim(config.DATA_FILE_TEST, config.CACHE_FILE_TEST, config.DATA_TIMEZONE_TEST))
    test = test[~test["trade_date"].isin(main_days)]
    range_days = main_days | set(test["trade_date"].unique())
    one = _drop_partial_last_day(_load_slim(config.DATA_FILE_1MIN, config.CACHE_FILE_1MIN, config.DATA_TIMEZONE))
    one = one[~one["trade_date"].isin(range_days)]

    one["source"] = "1min"
    main["source"] = "range_4R"
    test["source"] = "range_4R_test"
    bars = pd.concat([one, main, test], ignore_index=True)
    del one, main, test
    bars["source"] = bars["source"].astype("category")
    bars = bars.sort_values("ts_ny", kind="stable").reset_index(drop=True)
    os.makedirs(os.path.dirname(config.COMBINED_CACHE_FILE), exist_ok=True)
    bars.to_parquet(config.COMBINED_CACHE_FILE, index=False)
    return bars
