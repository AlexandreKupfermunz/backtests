"""
The same box breakout at any market open (China, London, New York).

Each session is defined in ITS OWN local time. For every local business day
we convert the session times to New York time (the bars are in New York time),
so daylight saving changes in any country are handled automatically.

Candles are anchored at the session open: a 4, 8 or 20 min candle always
starts exactly at the open (not at midnight).
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

NY_TZ = "America/New_York"
MINUTE_NS = 60 * 1_000_000_000


@dataclass(frozen=True)
class Session:
    key: str
    name: str
    tz: str
    box_start: str      # local HH:MM
    open: str           # local HH:MM (box ends here)
    last_signal: str    # local HH:MM (the breakout candle must close by then)
    flat_session: str   # local HH:MM (default time exit)
    flat_early: str     # local HH:MM (shorter holding, tested as an exit option)
    skip_nyse_holidays: bool


SESSIONS = [
    Session("china", "China open (Shanghai / Hong Kong 09:30)", "Asia/Shanghai",
            "09:00", "09:30", "14:00", "14:55", "12:00", False),
    Session("london", "London open (08:00)", "Europe/London",
            "07:30", "08:00", "12:00", "13:25", "10:30", False),
    Session("newyork", "New York open (09:30)", NY_TZ,
            "09:00", "09:30", "15:00", "15:55", "12:00", True),
]


def _local_to_ny(local_days, hhmm, tz):
    parts = hhmm.split(":")
    offset = pd.Timedelta(hours=int(parts[0]), minutes=int(parts[1]))
    local = (local_days + offset).tz_localize(tz)
    return local.tz_convert(NY_TZ).tz_localize(None).values.astype("datetime64[ns]").astype(np.int64)


def build_session_days(bar_ts_ns, session, holidays):
    """
    One row per local business day with usable data:
    New York timestamps (int ns) of the session times and the matching bar indices.
    """
    first = pd.Timestamp(bar_ts_ns[0]).normalize() + pd.Timedelta(days=1)
    last = pd.Timestamp(bar_ts_ns[-1]).normalize()
    local_days = pd.bdate_range(first, last)
    if session.skip_nyse_holidays:
        local_days = local_days[~local_days.isin(pd.to_datetime(list(holidays)))]

    t = {}
    for field in ["box_start", "open", "last_signal", "flat_session", "flat_early"]:
        t[field] = _local_to_ny(local_days, getattr(session, field), session.tz)
    idx = {}
    for field, values in t.items():
        idx[field] = np.searchsorted(bar_ts_ns, values, side="left")

    n_bars = len(bar_ts_ns)
    box_bars = idx["open"] - idx["box_start"]
    first_30 = np.searchsorted(bar_ts_ns, t["open"] + 30 * MINUTE_NS, side="left") - idx["open"]
    has_flat_bar = idx["flat_session"] < n_bars
    flat_index = np.minimum(idx["flat_session"], n_bars - 1)
    box_index = np.minimum(idx["box_start"], n_bars - 1)
    near_box = np.abs(bar_ts_ns[box_index] - t["box_start"]) < 30 * MINUTE_NS
    # Last bar the trade may use. If the market stops before the flat time (US half days close at 13:15),
    # the bar found at "flat time" is in the next session: then stop one bar earlier and exit at that close.
    gap_before_flat = (bar_ts_ns[flat_index] - t["flat_session"]) > 30 * MINUTE_NS
    i_last = np.where(gap_before_flat, idx["flat_session"] - 1, idx["flat_session"])
    i_last = np.minimum(i_last, n_bars - 1)
    session_ran = bar_ts_ns[i_last] > t["open"] + 30 * MINUTE_NS
    keep = (box_bars >= 5) & (first_30 >= 10) & has_flat_bar & near_box & session_ran

    days = pd.DataFrame({"local_date": local_days})
    for field in t:
        days[field + "_ns"] = t[field]
        days["i_" + field] = idx[field]
    days["i_last"] = i_last
    return days[keep].reset_index(drop=True)


def find_session_breakouts(bar_ts_ns, high, low, close, open_, days, tf_minutes, slip):
    """
    First candle (of tf_minutes, anchored at the open) that closes outside the box.
    Returns arrays aligned on `days` (direction 0 = no breakout that day).
    """
    n = len(days)
    width = tf_minutes * MINUTE_NS
    out = {
        "direction": np.zeros(n, dtype=np.int64),
        "entry_bar": np.full(n, -1, dtype=np.int64),
        "entry_raw": np.full(n, np.nan),
        "entry_fill": np.full(n, np.nan),
        "signal_end_ns": np.zeros(n, dtype=np.int64),
        "box_high": np.full(n, np.nan),
        "box_low": np.full(n, np.nan),
    }
    i_box = days["i_box_start"].values
    i_open = days["i_open"].values
    i_sig = days["i_last_signal"].values
    i_end = days["i_last"].values
    open_ns = days["open_ns"].values
    last_sig_ns = days["last_signal_ns"].values
    for j in range(n):
        bh = high[i_box[j]:i_open[j]].max()
        bl = low[i_box[j]:i_open[j]].min()
        out["box_high"][j] = bh
        out["box_low"][j] = bl
        a = i_open[j]
        b = i_sig[j]
        if b <= a:
            continue
        k = (bar_ts_ns[a:b] - open_ns[j]) // width
        last_pos = np.append(np.nonzero(np.diff(k))[0], len(k) - 1)
        ends = open_ns[j] + (k[last_pos] + 1) * width
        closes = close[a + last_pos]
        hit = (ends <= last_sig_ns[j]) & ((closes > bh) | (closes < bl))
        if not hit.any():
            continue
        f = int(np.argmax(hit))
        entry_bar = a + int(last_pos[f]) + 1
        if entry_bar > i_end[j]:
            continue
        if closes[f] > bh:
            d = 1
        else:
            d = -1
        out["direction"][j] = d
        out["entry_bar"][j] = entry_bar
        out["entry_raw"][j] = open_[entry_bar]
        out["entry_fill"][j] = open_[entry_bar] + d * slip
        out["signal_end_ns"][j] = ends[f]
    out["box_mid"] = (out["box_high"] + out["box_low"]) / 2.0
    return out
