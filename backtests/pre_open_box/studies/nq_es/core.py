"""
Core of the NQ / ES study: aligned session days, signals of both markets, entries of every variant,
risk per stop and simulation (same numba engine as the multi study: pre_open/multi/engine.py).

Prices are in ticks. One row = one New York day kept on BOTH markets.
Exit index = (stop_i * len(FLATS) + flat_i) * N_T + target_i   (last target slot = no target).
"""
import numpy as np
import pandas as pd

import _paths
from pre_open.multi import design
from pre_open.multi.data import MarketArrays
from pre_open.multi.engine import simulate_targets
from pre_open.multi.markets import MARKETS
from pre_open.multi.sessions import SESSIONS
from pre_open.multi.study import SessionDays, AtrTables

MINUTE_NS = 60 * 1_000_000_000
TFS = [1, 2, 5]
STOPS = ["box", "box_mid", "candle", "atr1", "atr2"]
ATR_MULT = {"atr1": 1.0, "atr2": 2.0}
TARGETS = np.array([1.0, 1.5, 2.0, 3.0, 5.0])
TARGET_LABELS = ["1", "1.5", "2", "3", "5", "none"]
N_T = len(TARGETS) + 1
FLATS = ["session", "early"]
N_EX = len(STOPS) * len(FLATS) * N_T
Z_LOOKBACK = 20
OTHER = {"NQ": "ES", "ES": "NQ"}


def exit_index(stop_i, flat_i, target_i):
    return (stop_i * len(FLATS) + flat_i) * N_T + target_i


def load_market(key):
    if key == "NQ":
        from fresh_arrays import FreshArrays
        return FreshArrays()
    return MarketArrays("ES")


class Market:
    """Bars, session days restricted to the common days, breakouts per candle size, ATR tables."""

    def __init__(self, key, arr, sd, rows, tfs):
        m = MARKETS[key]
        self.key = key
        self.arr = arr
        self.slip = float(m.slip_ticks)
        self.comm = float(m.commission_ticks())
        self.floor = float(design.min_risk_ticks(m))
        self.i_box = sd.i_box[rows]
        self.i_open = sd.i_open[rows]
        self.i_sig = sd.i_sig[rows]
        self.i_last = sd.i_last[rows]
        self.open_ns = sd.open_ns[rows]
        self.last_sig_ns = sd.last_sig_ns[rows]
        self.flat_bar = {"session": sd.flat_bar["session"][rows], "early": sd.flat_bar["early"][rows]}
        self.box_start_ns = sd.days["box_start_ns"].values[rows].astype(np.int64)
        self.flat_session_ns = sd.days["flat_session_ns"].values[rows].astype(np.int64)
        self.flat_early_ns = sd.days["flat_early_ns"].values[rows].astype(np.int64)
        n = len(rows)
        self.box_high = np.full(n, np.nan)
        self.box_low = np.full(n, np.nan)
        for j in range(n):
            a = self.i_box[j]
            b = self.i_open[j]
            self.box_high[j] = float(arr.h[a:b].max())
            self.box_low[j] = float(arr.l[a:b].min())
        self.br = {}
        self.atr = AtrTables(arr, tfs)

    def close_before(self, times_ns):
        """Close of the last bar strictly before each time."""
        i = np.searchsorted(self.arr.ts, times_ns, side="left") - 1
        return self.arr.c[np.maximum(i, 0)].astype(np.float64)

    def bar_at(self, times_ns):
        """First bar at or after each time (= the entry bar of the engine)."""
        return np.searchsorted(self.arr.ts, times_ns, side="left").astype(np.int64)

    def candle_extremes(self, end_ns, tf):
        """High and low of the bars in [end - tf, end)."""
        a = np.searchsorted(self.arr.ts, end_ns - tf * MINUTE_NS, side="left")
        b = np.searchsorted(self.arr.ts, end_ns, side="left")
        hi = np.full(len(end_ns), np.nan)
        lo = np.full(len(end_ns), np.nan)
        for j in range(len(end_ns)):
            if b[j] > a[j]:
                hi[j] = float(self.arr.h[a[j]:b[j]].max())
                lo[j] = float(self.arr.l[a[j]:b[j]].min())
        return hi, lo


def build_markets(first_day, last_day, tfs=None):
    """Both markets on the common New York days in [first_day, last_day]."""
    if tfs is None:
        tfs = TFS
    raw = {}
    sds = {}
    for key in ["NQ", "ES"]:
        arr = load_market(key)
        sd = SessionDays(arr, SESSIONS["newyork"], first_day, last_day)
        raw[key] = arr
        sds[key] = sd
    common = sds["NQ"].local.intersection(sds["ES"].local)
    markets = {}
    for key in ["NQ", "ES"]:
        rows = np.flatnonzero(np.asarray(sds[key].local.isin(common)))
        mk = Market(key, raw[key], sds[key], rows, tfs)
        for tf in tfs:
            full = sds[key].breakouts(tf, MARKETS[key].slip_ticks)
            sub = {}
            for name in full:
                sub[name] = np.asarray(full[name])[rows]
            mk.br[tf] = sub
        markets[key] = mk
    return markets, pd.DatetimeIndex(common)


def rolling_z(x, lookback):
    """x / mean(|x|) of the previous `lookback` days (NaN before enough history). No look-ahead."""
    out = np.full(len(x), np.nan)
    ax = np.abs(x)
    for j in range(lookback, len(x)):
        past = ax[j - lookback:j]
        past = past[np.isfinite(past)]
        if len(past) >= lookback // 2:
            scale = past.mean()
            if scale > 0:
                out[j] = x[j] / scale
    return out


def features(markets):
    """Pre-open strength z (09:00-09:30) and first-candle strength z per candle size, per market."""
    f = {}
    for key, mk in markets.items():
        c_box = mk.close_before(mk.box_start_ns)
        c_open = mk.close_before(mk.open_ns)
        f[(key, "pre")] = rolling_z(np.log(c_open / c_box), Z_LOOKBACK)
        for tf in TFS:
            c_end = mk.close_before(mk.open_ns + tf * MINUTE_NS)
            f[(key, "first", tf)] = rolling_z(np.log(c_end / c_open), Z_LOOKBACK)
    return f


class Entries:
    """Entries of one variant on the traded market: per day direction (0 = no trade), entry bar, entry time."""

    def __init__(self, direction, entry_bar, entry_ns, tf):
        self.direction = direction.astype(np.int64)
        self.entry_bar = entry_bar.astype(np.int64)
        self.entry_ns = entry_ns.astype(np.int64)
        self.tf = tf


def own_breakout(mk, tf, keep):
    b = mk.br[tf]
    d = np.where(keep, b["direction"], 0)
    return Entries(d, b["entry_bar"], b["signal_end"], tf)


def entry_at(mk, times_ns, direction, tf):
    bars = mk.bar_at(times_ns)
    d = direction.copy()
    late = bars > mk.i_last
    d[late] = 0
    return Entries(d, bars, times_ns, tf)


def risk_ticks(mk, en, stop):
    """Initial risk in ticks from the fill (NaN = no trade)."""
    d = en.direction
    ok = (d != 0) & (en.entry_bar >= 0) & (en.entry_bar < len(mk.arr.ts))
    safe_bar = np.where(ok, en.entry_bar, 0)
    raw = mk.arr.o[safe_bar].astype(np.float64)
    fill = raw + d * mk.slip
    if stop == "box":
        risk = np.where(d > 0, fill - mk.box_low, mk.box_high - fill)
    elif stop == "box_mid":
        mid = (mk.box_high + mk.box_low) / 2.0
        risk = d * (fill - mid)
    elif stop == "candle":
        hi, lo = mk.candle_extremes(en.entry_ns, en.tf)
        risk = np.where(d > 0, fill - lo, hi - fill)
    else:
        atr = mk.atr.at(en.tf, en.entry_ns)
        risk = ATR_MULT[stop] * atr
    risk = np.asarray(risk, dtype=np.float64)
    risk[~ok] = np.nan
    risk[~(risk > 0)] = np.nan
    risk[risk < mk.floor] = np.nan
    return risk, raw


def simulate(mk, en, risk, raw, flat, mirror):
    """R per day for every target (+ none): shape (n_days, N_T)."""
    d = en.direction.copy()
    if mirror:
        d = -d
    fill = raw + d * mk.slip
    flat_bar = mk.flat_bar[flat]
    r = risk.copy()
    r[en.entry_bar >= flat_bar] = np.nan
    r[d == 0] = np.nan
    entry_bar = np.where(np.isfinite(r), en.entry_bar, -1)
    profit, _ = simulate_targets(mk.arr.o, mk.arr.h, mk.arr.l, mk.arr.c, entry_bar, flat_bar, mk.i_last,
                                 d.astype(np.int64), fill, r, TARGETS, mk.slip)
    return (profit - mk.comm) / r[:, None]


def run_entries(mk, en):
    """R and mirror R arrays, shape (N_EX, n_days), float32."""
    n = len(en.direction)
    r_act = np.full((N_EX, n), np.nan, dtype=np.float32)
    r_mir = np.full((N_EX, n), np.nan, dtype=np.float32)
    for si, stop in enumerate(STOPS):
        risk, raw = risk_ticks(mk, en, stop)
        for fi, flat in enumerate(FLATS):
            e0 = exit_index(si, fi, 0)
            r_act[e0:e0 + N_T] = simulate(mk, en, risk, raw, flat, False).T
            r_mir[e0:e0 + N_T] = simulate(mk, en, risk, raw, flat, True).T
    return r_act, r_mir


def variant_entries(markets, feats, x_key):
    """List of (variant, k, tf, Entries) for traded market X. Follow side only; fades are mirrors."""
    y_key = OTHER[x_key]
    mx = markets[x_key]
    my = markets[y_key]
    rel = feats[(x_key, "pre")] - feats[(y_key, "pre")]
    out = []
    for tf in TFS:
        bx = mx.br[tf]
        by = my.br[tf]
        dx = bx["direction"]
        dy = by["direction"]
        ex = bx["signal_end"]
        ey = by["signal_end"]
        x_broke = dx != 0
        confirmed = x_broke & (dy == dx) & (ey <= ex)
        out.append(("V0_base", None, tf, own_breakout(mx, tf, x_broke)))
        out.append(("V1_confirme", None, tf, own_breakout(mx, tf, confirmed)))
        out.append(("V2_non_confirme", None, tf, own_breakout(mx, tf, x_broke & (~confirmed))))
        with_force = x_broke & np.isfinite(rel) & (dx * rel > 0)
        against = x_broke & np.isfinite(rel) & (dx * rel < 0)
        out.append(("V5_cassure_avec_force", None, tf, own_breakout(mx, tf, with_force)))
        out.append(("V6_cassure_contre_force", None, tf, own_breakout(mx, tf, against)))
        y_first = (dy != 0) & ((dx == 0) | (ex > ey))
        d3 = np.where(y_first, dy, 0)
        t3 = np.where(y_first, ey, mx.open_ns)
        out.append(("V3_leader", None, tf, entry_at(mx, t3, d3, tf)))
        z_first = feats[(y_key, "first", tf)]
        for k in [1.0, 1.5]:
            strong = np.isfinite(z_first) & (np.abs(z_first) > k)
            d7 = np.where(strong, np.sign(z_first), 0).astype(np.int64)
            out.append(("V7_depart_fort_Y", k, tf, entry_at(mx, mx.open_ns + tf * MINUTE_NS, d7, tf)))
    for k in [0.5, 1.0]:
        strong = np.isfinite(rel) & (np.abs(rel) > k)
        d4 = np.where(strong, np.sign(rel), 0).astype(np.int64)
        out.append(("V4_force_relative_0930", k, 5, entry_at(mx, mx.open_ns, d4, 5)))
    return out
