"""Trading days, session bounds and time split.

The data is in Brussels time without time zone ('file time').
So each session bound (in its own time zone) is converted to seconds
of 'file time', with zoneinfo through pandas.
"""
import datetime as dt

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from lib import accounts
from lib import config
from lib import data_loader

FILE_TZ = "Europe/Brussels"
DISCOVERY_SHARE = 0.50
VALIDATION_SHARE = 0.30
LAST_DAY_EXCLUDED = dt.date(2026, 11, 27)   # partial session (export made during the day)
EARLY_CLOSE_GAP_MIN = 30                    # end of data > 30 min before the cut = half session
EARLY_CLOSE_MARGIN_MIN = 5                  # we cut 5 min before the end of the half session
HOLIDAY_END_NY = "13:00"                    # NQ session ended before 13:00 NY = US holiday


def to_file_seconds(day, hhmm, tz_name):
    """'HH:MM' of day 'day' in tz_name -> seconds of file time (Brussels)."""
    stamp = pd.Timestamp("%s %s" % (day.isoformat(), hhmm)).tz_localize(tz_name)
    local = stamp.tz_convert(FILE_TZ).tz_localize(None)
    return int(local.value // 1_000_000_000)


def file_seconds_to_tz(seconds, tz_name):
    naive = pd.to_datetime(seconds, unit="s")
    aware = pd.DatetimeIndex(naive).tz_localize(FILE_TZ, ambiguous="NaT", nonexistent="NaT")
    return aware.tz_convert(tz_name)


def load_ticks(symbol):
    """1 second bars in whole ticks: ts (int64), open/high/low/close (int32)."""
    path = data_loader.build_1s_parquet(symbol)
    table = pq.read_table(path, columns=["ts", "open", "high", "low", "close"])
    tick = config.TICK_SIZE[symbol]
    out = {"ts": table.column("ts").to_numpy()}
    for name in ["open", "high", "low", "close"]:
        prices = table.column(name).to_numpy()
        out[name] = np.rint(prices / tick).astype(np.int32)
        del prices
    del table
    return out


def candidate_days(ts, open_tz):
    """Weekdays (in the time zone of the open) present in the data."""
    first = file_seconds_to_tz(np.array([ts[0]]), open_tz)[0].date()
    last = file_seconds_to_tz(np.array([ts[-1]]), open_tz)[0].date()
    days = []
    for d in pd.bdate_range(first, last):
        days.append(d.date())
    return days


def session_bounds(day, account_name):
    """Nominal bounds of a day in seconds of file time."""
    acc = accounts.ACCOUNTS[account_name]
    open_sec = to_file_seconds(day, acc["open"], acc["open_tz"])
    if acc["calendar"] == "ASIA":
        # cut at 08:45 Brussels the same day (the Shanghai open is around 02:30/03:30 Brussels)
        brussels_day = file_seconds_to_tz(np.array([open_sec]), FILE_TZ)[0].date()
        cut_sec = to_file_seconds(brussels_day, acc["cut"], acc["cut_tz"])
    else:
        cut_sec = to_file_seconds(day, acc["cut"], acc["cut_tz"])
    return open_sec, cut_sec


def us_holidays_from_nq(nq_ts):
    """Days where the NQ session (09:30 NY ->) ends before 13:00 NY: US holidays."""
    holidays = set()
    for day in candidate_days(nq_ts, "America/New_York"):
        open_sec = to_file_seconds(day, "09:30", "America/New_York")
        end_sec = to_file_seconds(day, "16:00", "America/New_York")
        limit_sec = to_file_seconds(day, HOLIDAY_END_NY, "America/New_York")
        first = np.searchsorted(nq_ts, open_sec, side="left")
        last = np.searchsorted(nq_ts, end_sec, side="left")
        if last <= first:
            continue
        if nq_ts[last - 1] < limit_sec:
            holidays.add(day)
    return holidays


def split_dates(ny_trading_days):
    """End date of discovery and of validation (the rest = hold-out)."""
    days = sorted(ny_trading_days)
    n = len(days)
    n_disc = int(n * DISCOVERY_SHARE)
    n_val = int(n * VALIDATION_SHARE)
    return {
        "n_days": n,
        "discovery_start": days[0].isoformat(),
        "discovery_end": days[n_disc - 1].isoformat(),
        "validation_end": days[n_disc + n_val - 1].isoformat(),
        "holdout_start": days[n_disc + n_val].isoformat(),
        "holdout_end": days[-1].isoformat(),
        "n_discovery": n_disc, "n_validation": n_val, "n_holdout": n - n_disc - n_val,
    }


def period_of(day, split, use_split):
    if not use_split:
        return "all"
    text = day.isoformat()
    if text <= split["discovery_end"]:
        return "discovery"
    if text <= split["validation_end"]:
        return "validation"
    return "holdout"
