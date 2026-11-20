"""
One row per New York trading day: the box, the day window of bars and the day features.

Box        : high / low of the bars STARTING in [09:00, 09:30) New York time.
Window     : bars starting in [09:30, 16:00) are kept for the trade (exit at 15:55 at the latest).
Days kept  : NYSE business days, no holiday, no half day ; at least 5 box bars ; at least one bar
             before 09:00 ; no hole of more than 30 min between 09:00 and 15:55.
ATRn       : mean of the true range of the n previous Globex days (18:00 -> 17:00), in ticks.
night_dir  : sign(last price before 09:30 - last price before 16:00 of the previous kept day).
box_ratio  : box height / ATR20 ; small box = ratio <= median of the 60 previous days (past only).
"""
import numpy as np
import pandas as pd

SEC = 1_000_000_000
MIN = 60 * SEC
DAY = 86400 * SEC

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

# Times of the day, minutes after midnight New York
T_BOX = 9 * 60
T_OPEN = 9 * 60 + 30
WINDOW_ENDS = [10 * 60, 10 * 60 + 30, 11 * 60 + 30]          # last entry: bar starting before this time
EXIT_TIMES = [11 * 60 + 30, 12 * 60, 15 * 60 + 55]           # forced exit
T_END = 16 * 60


def trade_date(ns):
    return (np.asarray(ns, dtype=np.int64) + 6 * 3600 * SEC) // DAY * DAY


def daily_atr(ts, h, l, c):
    """dict: Globex trade date (ns) -> (ATR5, ATR20) of the PREVIOUS days, in ticks."""
    td = trade_date(ts)
    starts = np.flatnonzero(np.concatenate([[True], td[1:] != td[:-1]]))
    ends = np.concatenate([starts[1:], [len(ts)]])
    hi = np.maximum.reduceat(h, starts).astype(np.float64)
    lo = np.minimum.reduceat(l, starts).astype(np.float64)
    cl = c[ends - 1].astype(np.float64)
    prev_cl = np.concatenate([[np.nan], cl[:-1]])
    tr = np.empty(len(hi))
    for i in range(len(hi)):
        if np.isnan(prev_cl[i]):
            tr[i] = hi[i] - lo[i]
        else:
            tr[i] = max(hi[i], prev_cl[i]) - min(lo[i], prev_cl[i])
    s = pd.Series(tr)
    a5 = s.shift(1).rolling(5, min_periods=5).mean().values
    a20 = s.shift(1).rolling(20, min_periods=20).mean().values
    out = {}
    for i in range(len(hi)):
        out[int(td[starts[i]])] = (a5[i], a20[i])
    return out


def build_days(ts, o, h, l, c):
    """Returns (days DataFrame, window arrays dict). Window arrays are the concatenated day windows."""
    atr = daily_atr(ts, h, l, c)
    first = pd.Timestamp(int(ts[0])).normalize() + pd.Timedelta(days=1)
    last = pd.Timestamp(int(ts[-1])).normalize() - pd.Timedelta(days=1)
    bdays = pd.bdate_range(first, last)
    bad = pd.to_datetime(NYSE_HOLIDAYS + US_EARLY_CLOSES)
    bdays = bdays[~bdays.isin(bad)]
    rows = []
    w_ts = []
    w_o = []
    w_h = []
    w_l = []
    w_c = []
    pos = 0
    prev_close = np.nan
    for d in bdays:
        d0 = int(d.value)
        i_pre = int(np.searchsorted(ts, d0 + T_BOX * MIN))
        i_open = int(np.searchsorted(ts, d0 + T_OPEN * MIN))
        i_end = int(np.searchsorted(ts, d0 + T_END * MIN))
        if i_pre == 0 or i_open - i_pre < 5 or i_end - i_open < 20:
            continue
        seg = ts[i_pre:i_end]
        if np.max(np.diff(np.concatenate([[d0 + T_BOX * MIN], seg, [d0 + (T_END - 5) * MIN]]))) > 30 * MIN:
            continue
        box_hi = int(h[i_pre:i_open].max())
        box_lo = int(l[i_pre:i_open].min())
        last_before_open = float(c[i_open - 1])
        a5, a20 = atr.get(int(trade_date(d0 + T_OPEN * MIN)), (np.nan, np.nan))
        night = 0
        if not np.isnan(prev_close):
            if last_before_open > prev_close:
                night = 1
            elif last_before_open < prev_close:
                night = -1
        n = i_end - i_open
        row = {"date": d.strftime("%Y-%m-%d"), "day_ns": d0, "w0": pos, "w1": pos + n,
               "box_hi": box_hi, "box_lo": box_lo, "box": box_hi - box_lo,
               "atr5": a5, "atr20": a20, "night": night, "px_open": last_before_open,
               "n_box_bars": i_open - i_pre}
        rows.append(row)
        w_ts.append(ts[i_open:i_end] - d0)
        w_o.append(o[i_open:i_end])
        w_h.append(h[i_open:i_end])
        w_l.append(l[i_open:i_end])
        w_c.append(c[i_open:i_end])
        pos += n
        prev_close = float(c[i_end - 1])
    days = pd.DataFrame(rows)
    ratio = days["box"] / days["atr20"]
    med = ratio.shift(1).rolling(60, min_periods=60).median()
    days["box_ratio"] = ratio
    small = np.zeros(len(days), dtype=np.int8)
    for i in range(len(days)):
        if np.isnan(med.iloc[i]) or np.isnan(ratio.iloc[i]):
            small[i] = -1
        elif ratio.iloc[i] <= med.iloc[i]:
            small[i] = 1
        else:
            small[i] = 0
    days["small_box"] = small
    win = {"t": np.concatenate(w_ts).astype(np.int64), "o": np.concatenate(w_o).astype(np.int64),
           "h": np.concatenate(w_h).astype(np.int64), "l": np.concatenate(w_l).astype(np.int64),
           "c": np.concatenate(w_c).astype(np.int64)}
    return days, win
