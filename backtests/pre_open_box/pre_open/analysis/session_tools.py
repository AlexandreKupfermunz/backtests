"""
Small helpers to run ONE session config (box stop) and get its daily R,
plus the "drift check": is the breakout better than simply being long
(or short) at the same time with the same risk?
"""
import numpy as np
import pandas as pd

import config
from pre_open.strategy.sessions import SESSIONS, build_session_days, find_session_breakouts
from pre_open.execution.simulator import simulate_trades


class SessionArrays:
    def __init__(self, bars):
        self.ts = bars["ts_ny"].values.astype("datetime64[ns]").astype(np.int64)
        self.o = bars["open"].values.astype(np.float64)
        self.h = bars["high"].values.astype(np.float64)
        self.l = bars["low"].values.astype(np.float64)
        self.c = bars["close"].values.astype(np.float64)
        self.slip = config.SLIPPAGE_TICKS * config.TICK_SIZE
        self.comm = config.COMMISSION_PER_ROUND_TURN / config.POINT_VALUE


def get_session(key):
    for s in SESSIONS:
        if s.key == key:
            return s
    raise ValueError(key)


def run_box_config(arr, session_key, tf, target_r):
    """Actual and mirror R per day (box stop, no trailing, session flat), plus the direction."""
    s = get_session(session_key)
    days = build_session_days(arr.ts, s, config.NYSE_HOLIDAYS)
    br = find_session_breakouts(arr.ts, arr.h, arr.l, arr.c, arr.o, days, tf, arr.slip)
    d = br["direction"]
    risk = np.where(d > 0, br["entry_fill"] - br["box_low"], br["box_high"] - br["entry_fill"])
    risk = np.where(d != 0, risk, np.nan)
    flat = days["i_flat_session"].values.astype(np.int64)
    last = days["i_last"].values.astype(np.int64)
    p, _, _ = simulate_trades(arr.o, arr.h, arr.l, arr.c, br["entry_bar"], flat, last, d, br["entry_fill"], risk,
                              target_r, 0, 0.0, 0.0, arr.slip)
    md = -d
    pm, _, _ = simulate_trades(arr.o, arr.h, arr.l, arr.c, br["entry_bar"], flat, last, md,
                               br["entry_raw"] + md * arr.slip, risk, target_r, 0, 0.0, 0.0, arr.slip)
    r = (p - arr.comm) / risk
    rm = (pm - arr.comm) / risk
    return days["local_date"].values, d, r, rm


def t_of(x):
    x = x[~np.isnan(x)]
    if len(x) < 2:
        return len(x), np.nan, np.nan
    return len(x), float(x.mean()), float(x.mean() / x.std(ddof=1) * np.sqrt(len(x)))


def drift_table(dates, d, r, rm, discovery_end):
    in_d = dates <= np.datetime64(pd.Timestamp(discovery_end))
    rows = []
    variants = [
        ("follow the breakout (both sides)", r),
        ("FADE the breakout", rm),
        ("always LONG, same time and risk", np.where(d > 0, r, rm)),
        ("always SHORT, same time and risk", np.where(d < 0, r, rm)),
        ("breakout longs only", np.where(d > 0, r, np.nan)),
        ("breakout shorts only", np.where(d < 0, r, np.nan)),
    ]
    for name, x in variants:
        n_d, m_d, t_d = t_of(x[in_d])
        n_v, m_v, t_v = t_of(x[~in_d])
        rows.append({"version": name, "D trades": n_d, "D mean R": m_d, "D t": t_d,
                     "V trades": n_v, "V mean R": m_v, "V t": t_v})
    return pd.DataFrame(rows)
