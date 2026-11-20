"""
The three opens of the study, in LOCAL time (converted to New York time day by day, so the
daylight saving rules of each country apply). Same hours as pre_open_box/pre_open/multi/sessions.py.

    asia    Chine 09:30 Pekin      last signal 14:00, flat 14:55 (Pekin)
    europe  Londres 08:00          last signal 12:00, flat 13:25 (Londres)   (= Francfort 09:00)
    ny      New York 09:30         last signal 15:00, flat 15:55 ; NYSE holidays skipped ;
                                   half days: last signal 13:00, flat 13:10
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

NY_TZ = "America/New_York"
SEC = 1_000_000_000
MIN = 60 * SEC

NYSE_HOLIDAYS = [
    "2024-01-01", "2024-01-15", "2024-02-19", "2024-03-29", "2024-05-27", "2024-06-19",
    "2024-07-04", "2024-09-02", "2024-11-28", "2024-12-25",
    "2025-01-01", "2025-01-09", "2025-01-20", "2025-02-17", "2025-04-18", "2025-05-26",
    "2025-06-19", "2025-07-04", "2025-09-01", "2025-11-27", "2025-12-25",
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19",
    "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25",
]
US_EARLY_CLOSES = ["2024-07-03", "2024-11-29", "2024-12-24", "2025-07-03", "2025-11-28", "2025-12-24",
                   "2026-11-27", "2026-12-24"]


@dataclass(frozen=True)
class Session:
    key: str
    name: str
    tz: str
    open: str
    last_signal: str
    flat: str
    us_calendar: bool


SESSIONS = {
    "asia": Session("asia", "Asie (Chine 09:30 Pekin)", "Asia/Shanghai", "09:30", "14:00", "14:55", False),
    "europe": Session("europe", "Europe (Londres 08:00)", "Europe/London", "08:00", "12:00", "13:25", False),
    "ny": Session("ny", "New York 09:30", NY_TZ, "09:30", "15:00", "15:55", True),
}
SESSION_ORDER = ["asia", "europe", "ny"]


def minutes(hhmm):
    parts = hhmm.split(":")
    return int(parts[0]) * 60 + int(parts[1])


def local_to_ny(local_days, mins, tz):
    """local_days: DatetimeIndex of local dates (midnight). Returns New York time in int ns."""
    local = (local_days + pd.to_timedelta(mins, unit="m")).tz_localize(tz)
    return local.tz_convert(NY_TZ).tz_localize(None).values.astype("datetime64[ns]").astype(np.int64)


def session_times(session, first_day, last_day):
    """One row per local business day: open, last signal and flat times in New York time (int ns)."""
    days = pd.bdate_range(first_day, last_day)
    if session.us_calendar:
        days = days[~days.isin(pd.to_datetime(NYSE_HOLIDAYS))]
    early = np.zeros(len(days), dtype=bool)
    if session.us_calendar:
        early = np.asarray(days.isin(pd.to_datetime(US_EARLY_CLOSES)))
    open_ns = local_to_ny(days, minutes(session.open), session.tz)
    last_ns = local_to_ny(days, minutes(session.last_signal), session.tz)
    flat_ns = local_to_ny(days, minutes(session.flat), session.tz)
    if session.us_calendar:
        last_e = local_to_ny(days, minutes("13:00"), session.tz)
        flat_e = local_to_ny(days, minutes("13:10"), session.tz)
        last_ns = np.where(early, last_e, last_ns)
        flat_ns = np.where(early, flat_e, flat_ns)
    return pd.DataFrame({"local_date": days.strftime("%Y-%m-%d"), "open_ns": open_ns, "last_ns": last_ns,
                         "flat_ns": flat_ns, "early": early})
