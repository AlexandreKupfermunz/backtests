"""
Market opens of the multi-market study (NEXT_TESTS_multi_markets.md, table 4.5), in LOCAL time.

For every local business day the session times are converted to New York time (the bars are in
New York time), so the daylight saving rules of each country are applied automatically.

Box = high / low of the 30 min before the open (box_minutes can be changed for the 15 / 60 min check).
US sessions (New York, COMEX, NYMEX, New York 08:30) skip NYSE holidays and use the bot's early-close
rule on US half days: signals until 13:00, flat 13:10 New York.

A day is kept only if its data is complete:
- at least 5 bars in the box, a bar within 30 min of the box start, 10+ bars in the first 30 min,
- no gap of more than MAX_GAP_MIN minutes between bars from the box start to the flat time
  (a longer gap is a hole in the export, e.g. gold on 4-6 Nov 2026).
"""
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

NY_TZ = "America/New_York"
MINUTE_NS = 60 * 1_000_000_000
MAX_GAP_MIN = 60

# NYSE early closes (13:00 cash close, futures 13:15). 2026-07-02 is not one (July 3 is the holiday).
US_EARLY_CLOSES = ["2024-07-03", "2024-11-29", "2024-12-24", "2025-07-03", "2025-11-28", "2025-12-24",
                   "2026-11-27", "2026-12-24"]
EARLY_LAST_SIGNAL = "13:00"
EARLY_FLAT = "13:10"


@dataclass(frozen=True)
class Session:
    key: str
    name: str
    tz: str
    box_start: str      # local HH:MM
    open: str           # local HH:MM (box ends here)
    last_signal: str    # local HH:MM (the breakout candle must close by then)
    flat_session: str   # local HH:MM (default time exit)
    flat_early: str     # local HH:MM (short holding, tested as an exit option)
    us_calendar: bool   # skip NYSE holidays, early-close rule


SESSIONS = {
    "newyork": Session("newyork", "New York 09:30", NY_TZ, "09:00", "09:30", "15:00", "15:55", "12:00", True),
    "china": Session("china", "Chine 09:30 Pekin", "Asia/Shanghai", "09:00", "09:30", "14:00", "14:55", "12:00", False),
    "london": Session("london", "Londres 08:00", "Europe/London", "07:30", "08:00", "12:00", "13:25", "10:30", False),
    "comex": Session("comex", "COMEX 08:20 NY", NY_TZ, "07:50", "08:20", "11:30", "13:25", "10:30", True),
    "nymex": Session("nymex", "NYMEX 09:00 NY", NY_TZ, "08:30", "09:00", "12:00", "14:25", "11:00", True),
    "ny0830": Session("ny0830", "New York 08:30", NY_TZ, "08:00", "08:30", "10:30", "15:55", "11:30", True),
}


def _minutes(hhmm):
    parts = hhmm.split(":")
    return int(parts[0]) * 60 + int(parts[1])


def _hhmm(minutes):
    return "{:02d}:{:02d}".format(minutes // 60, minutes % 60)


def shifted(session, open_shift_min=0, box_minutes=30):
    """Same session with the open moved (placebo) and / or another box length. Signals and flat unchanged."""
    new_open = _minutes(session.open) + open_shift_min
    return replace(session, key=session.key + "_shift" + str(open_shift_min) + "_box" + str(box_minutes),
                   open=_hhmm(new_open), box_start=_hhmm(new_open - box_minutes))


def _local_to_ny(local_days, minutes, tz):
    local = (local_days + pd.to_timedelta(minutes, unit="m")).tz_localize(tz)
    return local.tz_convert(NY_TZ).tz_localize(None).values.astype("datetime64[ns]").astype(np.int64)


def build_session_days(ts, session, holidays, first_day=None, last_day=None, bad_intervals=()):
    """
    One row per local business day with complete data: New York times (int ns) of the session times
    and the matching bar indices. `holidays`: list of 'YYYY-MM-DD' (used only by US sessions).
    """
    first = pd.Timestamp(ts[0]).normalize() + pd.Timedelta(days=1)
    last = pd.Timestamp(ts[-1]).normalize()
    if first_day is not None:
        first = max(first, pd.Timestamp(first_day))
    if last_day is not None:
        last = min(last, pd.Timestamp(last_day))
    local_days = pd.bdate_range(first, last)
    if session.us_calendar:
        local_days = local_days[~local_days.isin(pd.to_datetime(list(holidays)))]
    early = np.zeros(len(local_days), dtype=bool)
    if session.us_calendar:
        early = np.asarray(local_days.isin(pd.to_datetime(US_EARLY_CLOSES)))

    minutes = {}
    for field in ["box_start", "open", "last_signal", "flat_session", "flat_early"]:
        minutes[field] = np.full(len(local_days), _minutes(getattr(session, field)), dtype=np.int64)
    minutes["last_signal"] = np.where(early, np.minimum(minutes["last_signal"], _minutes(EARLY_LAST_SIGNAL)),
                                      minutes["last_signal"])
    minutes["flat_session"] = np.where(early, np.minimum(minutes["flat_session"], _minutes(EARLY_FLAT)),
                                       minutes["flat_session"])
    minutes["flat_early"] = np.where(early, np.minimum(minutes["flat_early"], _minutes(EARLY_FLAT)),
                                     minutes["flat_early"])
    t = {}
    for field in minutes:
        t[field] = _local_to_ny(local_days, minutes[field], session.tz)
    idx = {}
    for field in t:
        idx[field] = np.searchsorted(ts, t[field], side="left")

    n_bars = len(ts)
    box_bars = idx["open"] - idx["box_start"]
    first_30 = np.searchsorted(ts, t["open"] + 30 * MINUTE_NS, side="left") - idx["open"]
    has_flat_bar = idx["flat_session"] < n_bars
    flat_index = np.minimum(idx["flat_session"], n_bars - 1)
    box_index = np.minimum(idx["box_start"], n_bars - 1)
    near_box = np.abs(ts[box_index] - t["box_start"]) < 30 * MINUTE_NS
    gap_before_flat = (ts[flat_index] - t["flat_session"]) > 30 * MINUTE_NS
    i_last = np.where(gap_before_flat, idx["flat_session"] - 1, idx["flat_session"])
    i_last = np.minimum(i_last, n_bars - 1)
    session_ran = ts[i_last] > t["open"] + 30 * MINUTE_NS

    # largest gap between bars inside [box start, flat]
    max_gap = np.zeros(len(local_days), dtype=np.int64)
    for j in range(len(local_days)):
        a = idx["box_start"][j]
        b = min(idx["flat_session"][j], n_bars - 1)
        if b > a:
            seg = ts[max(a - 1, 0):b + 1]
            max_gap[j] = int(np.max(np.diff(seg)))
        else:
            max_gap[j] = np.iinfo(np.int64).max
    no_hole = max_gap <= MAX_GAP_MIN * MINUTE_NS

    bad = np.zeros(len(local_days), dtype=bool)
    for a, b in bad_intervals:
        bad = bad | ((t["box_start"] <= b) & (t["flat_session"] >= a))

    keep = (box_bars >= 5) & (first_30 >= 10) & has_flat_bar & near_box & session_ran & no_hole & (~bad)
    days = pd.DataFrame({"local_date": local_days, "early_close": early})
    for field in t:
        days[field + "_ns"] = t[field]
        days["i_" + field] = idx[field]
    days["i_last"] = i_last
    days["max_gap_min"] = max_gap / MINUTE_NS
    days["box_bars"] = box_bars
    reasons = np.where(~has_flat_bar, "no data until flat",
              np.where(~near_box, "no bar near box start",
              np.where(box_bars < 5, "box < 5 bars",
              np.where(first_30 < 10, "first 30 min < 10 bars",
              np.where(~session_ran, "session did not run",
              np.where(~no_hole, "hole > 60 min in window",
              np.where(bad, "known data error", "ok")))))))
    days["status"] = reasons
    return days[keep].reset_index(drop=True), days
