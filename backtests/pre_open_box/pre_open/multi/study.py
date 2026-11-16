"""
Glue code of the multi-market study: session days, breakouts, risk per stop type, R per config.

R arrays have the shape (n_timeframes, n_exits, n_days) where
exit index = (stop_i * n_flats + flat_i) * n_targets_plus_none + target_i  (see design.config_index).
"""
import numpy as np
import pandas as pd

import config
from pre_open.multi import design
from pre_open.multi.engine import find_breakouts, simulate_targets, clock_candle_atr, value_at
from pre_open.multi.data import bad_interval_ns
from pre_open.multi.sessions import build_session_days

MINUTE_NS = 60 * 1_000_000_000
TARGETS = np.array(design.TARGETS, dtype=np.float64)
N_T = len(design.TARGETS) + 1


class SessionDays:
    """Days of one session on one market, restricted to [first_day, last_day] (local dates)."""

    def __init__(self, arr, session, first_day, last_day):
        self.arr = arr
        self.session = session
        self.days, self.all_days = build_session_days(arr.ts, session, config.NYSE_HOLIDAYS, first_day, last_day,
                                                      bad_interval_ns(getattr(arr, "key", "")))
        d = self.days
        self.local = pd.DatetimeIndex(d["local_date"])
        self.i_box = d["i_box_start"].values.astype(np.int64)
        self.i_open = d["i_open"].values.astype(np.int64)
        self.i_sig = d["i_last_signal"].values.astype(np.int64)
        self.i_last = d["i_last"].values.astype(np.int64)
        self.open_ns = d["open_ns"].values.astype(np.int64)
        self.last_sig_ns = d["last_signal_ns"].values.astype(np.int64)
        self.flat_bar = {"session": d["i_flat_session"].values.astype(np.int64),
                         "early": d["i_flat_early"].values.astype(np.int64)}

    def __len__(self):
        return len(self.days)

    def mask(self, start, end):
        return np.asarray((self.local >= pd.Timestamp(start)) & (self.local <= pd.Timestamp(end)))

    def breakouts(self, tf_minutes, slip_ticks):
        a = self.arr
        out = find_breakouts(a.ts, a.o, a.h, a.l, a.c, self.i_box, self.i_open, self.i_sig, self.i_last,
                             self.open_ns, self.last_sig_ns, tf_minutes * MINUTE_NS)
        keys = ["direction", "entry_bar", "entry_raw", "signal_end", "box_high", "box_low",
                "sig_high", "sig_low", "sig_close"]
        br = dict(zip(keys, out))
        d = br["direction"]
        br["entry_fill"] = br["entry_raw"] + d * slip_ticks
        br["box_mid"] = (br["box_high"] + br["box_low"]) / 2.0
        return br


class AtrTables:
    """Wilder ATR(14) of clock candles, one table per candle size (built once per market)."""

    def __init__(self, arr, timeframes):
        self.tables = {}
        for tf in timeframes:
            end, atr = clock_candle_atr(arr.ts, arr.h, arr.l, arr.c, tf * MINUTE_NS, 14)
            self.tables[tf] = (end, atr)

    def at(self, tf, times_ns):
        end, atr = self.tables[tf]
        return value_at(end, atr, times_ns)


def stop_risk(stop, br, atr_value):
    """Initial risk in ticks for each day (NaN = no trade), measured from the fill price."""
    d = br["direction"]
    fill = br["entry_fill"]
    if stop == "box":
        risk = np.where(d > 0, fill - br["box_low"], br["box_high"] - fill)
    elif stop == "box_mid":
        risk = d * (fill - br["box_mid"])
    elif stop == "candle":
        risk = np.where(d > 0, fill - br["sig_low"], br["sig_high"] - fill)
    elif stop in design.ATR_MULT:
        risk = design.ATR_MULT[stop] * atr_value
    else:
        raise ValueError(stop)
    risk = np.asarray(risk, dtype=np.float64)
    risk[d == 0] = np.nan
    risk[~(risk > 0)] = np.nan
    return risk


def simulate(arr, sd, br, risk, flat, slip, commission, mirror=False):
    """R per day for every target (+ no target): shape (n_days, N_T). Also returns exit bars."""
    d = br["direction"]
    fill = br["entry_fill"]
    if mirror:
        d = -d
        fill = br["entry_raw"] + d * slip
    flat_bar = sd.flat_bar[flat]
    risk = risk.copy()
    risk[br["entry_bar"] >= flat_bar] = np.nan      # amendment 1: no trade after the exit time
    profit, exit_bar = simulate_targets(arr.o, arr.h, arr.l, arr.c, br["entry_bar"], flat_bar, sd.i_last,
                                        d.astype(np.int64), fill, risk, TARGETS, float(slip))
    r = (profit - commission) / risk[:, None]
    return r, exit_bar


def run_grid(arr, market, sd, atr_tables, with_mirror=True, min_risk=True, progress=None):
    """
    Full grid of one market x session (both sides at once).
    Returns direction (n_tf, n_days) and R arrays (n_tf, n_exits, n_days) float32 (actual, mirror).
    """
    slip = market.slip_ticks
    comm = market.commission_ticks()
    floor = design.min_risk_ticks(market)
    n_tf = len(design.TIMEFRAMES)
    n_ex = len(design.STOPS) * len(design.FLATS) * N_T
    n_days = len(sd)
    direction = np.zeros((n_tf, n_days), dtype=np.int64)
    r_act = np.full((n_tf, n_ex, n_days), np.nan, dtype=np.float32)
    r_mir = None
    if with_mirror:
        r_mir = np.full((n_tf, n_ex, n_days), np.nan, dtype=np.float32)
    extras = []
    for ti, tf in enumerate(design.TIMEFRAMES):
        br = sd.breakouts(tf, slip)
        direction[ti] = br["direction"]
        atr_v = atr_tables.at(tf, br["signal_end"])
        extras.append({"box_size": br["box_high"] - br["box_low"], "atr": atr_v})
        for si, stop in enumerate(design.STOPS):
            risk = stop_risk(stop, br, atr_v)
            if min_risk:
                risk[risk < floor] = np.nan
            for fi, flat in enumerate(design.FLATS):
                e0 = (si * len(design.FLATS) + fi) * N_T
                r, _ = simulate(arr, sd, br, risk, flat, slip, comm)
                r_act[ti, e0:e0 + N_T, :] = r.T
                if with_mirror:
                    rm, _ = simulate(arr, sd, br, risk, flat, slip, comm, mirror=True)
                    r_mir[ti, e0:e0 + N_T, :] = rm.T
        if progress is not None:
            progress(tf)
    return direction, r_act, r_mir, extras


def t_stat(x):
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 2:
        return n, np.nan, np.nan
    sd = x.std(ddof=1)
    if sd == 0:
        return n, float(x.mean()), np.nan
    return n, float(x.mean()), float(x.mean() / sd * np.sqrt(n))


def max_drawdown(x):
    x = x[np.isfinite(x)]
    if len(x) == 0:
        return np.nan
    eq = np.cumsum(x)
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    return float(np.min(eq - peak))


def run_one(arr, market, session, first, last, tf, stop, flat, target_label, atr_tables, min_risk=True):
    """One config on one market x session: per-day direction, R and mirror R (NaN = no trade)."""
    slip = market.slip_ticks
    comm = market.commission_ticks()
    sd = SessionDays(arr, session, first, last)
    if len(sd) == 0:
        return pd.DataFrame(columns=["local_date", "direction", "r", "r_mirror", "risk"])
    br = sd.breakouts(tf, slip)
    atr_v = atr_tables.at(tf, br["signal_end"])
    risk = stop_risk(stop, br, atr_v)
    if min_risk:
        risk[risk < design.min_risk_ticks(market)] = np.nan
    t_i = design.TARGET_LABELS.index(target_label)
    r, exit_bar = simulate(arr, sd, br, risk, flat, slip, comm)
    rm, _ = simulate(arr, sd, br, risk, flat, slip, comm, mirror=True)
    out = pd.DataFrame({"local_date": sd.local, "direction": br["direction"], "r": r[:, t_i],
                        "r_mirror": rm[:, t_i], "risk": risk, "entry_bar": br["entry_bar"],
                        "exit_bar": exit_bar[:, t_i], "entry_fill": br["entry_fill"],
                        "signal_end": br["signal_end"], "box_high": br["box_high"], "box_low": br["box_low"]})
    return out


def side_series(df, side):
    """Breakout trades of one side, 'always this side' drift, and fade (mirror of this side's signals)."""
    d = df["direction"].values
    r = df["r"].values
    rm = df["r_mirror"].values
    if side == "long":
        s = 1
    else:
        s = -1
    brk = np.where(d == s, r, np.nan)
    drift = np.where(d == s, r, np.where(d == -s, rm, np.nan))
    fade = np.where(d == s, rm, np.nan)
    return brk, drift, fade
