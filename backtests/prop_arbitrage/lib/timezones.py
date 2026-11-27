"""Time conversions with zoneinfo (never an offset written by hand)."""
import pandas as pd

NEW_YORK = "America/New_York"
SHANGHAI = "Asia/Shanghai"
BRUSSELS = "Europe/Brussels"


def naive_seconds_to_utc(seconds, file_tz):
    """Seconds of 'file time' (no time zone) -> DatetimeIndex in UTC.

    Ambiguous or missing hours (clock change, on Sunday night)
    become NaT. The market is closed at those times.
    """
    naive = pd.to_datetime(seconds, unit="s")
    local = pd.DatetimeIndex(naive).tz_localize(file_tz, ambiguous="NaT",
                                                nonexistent="NaT")
    return local.tz_convert("UTC")


def local_time_to_utc(day, hhmm, tz_name):
    """One day (date) + 'HH:MM' in a time zone -> UTC Timestamp."""
    text = "%s %s" % (day.isoformat(), hhmm)
    stamp = pd.Timestamp(text).tz_localize(tz_name)
    return stamp.tz_convert("UTC")
