"""
Splitting into sessions.

An NQ Globex session goes from 18:00 to 17:00, New York time.
We work in New York time so we are not disturbed by the
weeks when Europe and the USA do not change the clock at the same time.

The Monday session starts on Sunday at 18:00: the SP of Friday
is therefore available "on Monday before the open".
"""
import numpy as np
import pandas as pd

NY = "America/New_York"


def add_session_columns(bars, profile_mode):
    """Adds:
        session   : date of the session (the day it ends)
        sec_ny    : seconds since midnight, New York time
        in_profile: True if the bar counts in the TPO profile
        in_trade  : True if we can trade during this bar
    and removes the 17:00-18:00 maintenance hour.
    """
    ts_ny = bars["ts"].dt.tz_convert(NY)
    sec = (ts_ny.dt.hour * 3600 + ts_ny.dt.minute * 60 + ts_ny.dt.second).to_numpy()

    # 17:00-18:00: market closed (maintenance). These bars are removed if there are any.
    keep = (sec < 17 * 3600) | (sec >= 18 * 3600)
    if not keep.all():
        bars = bars.loc[keep].reset_index(drop=True)
        ts_ny = ts_ny[keep].reset_index(drop=True)
        sec = sec[keep]

    # from 18:00, the bar belongs to the next day's session
    # session coded as an integer YYYYMMDD (lighter than a date object)
    shifted = ts_ny + pd.Timedelta(hours=6)
    code = shifted.dt.year * 10000 + shifted.dt.month * 100 + shifted.dt.day
    bars["session"] = code.to_numpy().astype(np.int32)
    bars["sec_ny"] = sec.astype(np.int32)

    if profile_mode == "RTH":
        rth = (sec >= 9 * 3600 + 30 * 60) & (sec < 16 * 3600)
        bars["in_profile"] = rth
    else:
        bars["in_profile"] = True

    # we trade the whole Globex session (levels can be touched at night)
    bars["in_trade"] = True
    return bars.reset_index(drop=True)


def session_end_utc(session_date):
    """End of session = 17:00 New York on the session day, in UTC seconds."""
    day = pd.Timestamp(str(int(session_date)))
    end = day.tz_localize(NY) + pd.Timedelta(hours=17)
    return int(end.tz_convert("UTC").value // 1_000_000_000)


def bracket_index(sec_ny, profile_mode, bracket_minutes):
    """Number of the TPO letter (0 = first half hour of the profile)."""
    if profile_mode == "RTH":
        start = 9 * 3600 + 30 * 60
        rel = sec_ny - start
    else:
        start = 18 * 3600
        rel = sec_ny - start
        rel = np.where(rel < 0, rel + 24 * 3600, rel)
    return (rel // (bracket_minutes * 60)).astype(np.int32)


def split_sessions(sessions, discovery_fraction, validation_fraction):
    """Calendar: discovery, validation, hold-out (in time order)."""
    sessions = sorted(sessions)
    n = len(sessions)
    n_disc = int(round(n * discovery_fraction))
    n_val = int(round(n * validation_fraction))
    split = {}
    for i, s in enumerate(sessions):
        if i < n_disc:
            split[s] = "discovery"
        elif i < n_disc + n_val:
            split[s] = "validation"
        else:
            split[s] = "holdout"
    return split
