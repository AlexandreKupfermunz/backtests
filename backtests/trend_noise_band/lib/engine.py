"""
Trade engine on 5-minute bars.

Timing:
- The signal is read at the CLOSE of bar e-1.
- Entry at the OPEN of bar e (+ slippage). Entry bar start must be in [first_entry, last_entry].
- R = initial risk = stop_atr * ATR(signal bar).
- The stop is fixed inside a bar. It is updated only at bar closes (trailing),
  so there is no "which came first, high or low?" problem:
    * bar opens beyond the stop  -> exit at the open (gap)
    * bar trades through the stop -> exit at the stop
- Trailing (long): highest high since entry - trail_atr * ATR(current bar), only moves up.
- Flat at the open of the 15:55 bar. On half days: at the close of the last regular-hours bar.
- Slippage on every fill, commission per round trip.

Outcomes are computed once for every possible entry bar and both directions.
Then a strategy is just "which entries, in which direction, one position at a time".
"""
import numpy as np
import pandas as pd


def _hhmm_to_min(text):
    parts = text.split(":")
    return int(parts[0]) * 60 + int(parts[1])


class BarData:
    """Numpy view of the bars plus calendar helpers."""

    def __init__(self, bars, atr_series):
        self.index = bars.index
        self.o = bars["open"].to_numpy(dtype=np.float64)
        self.h = bars["high"].to_numpy(dtype=np.float64)
        self.l = bars["low"].to_numpy(dtype=np.float64)
        self.c = bars["close"].to_numpy(dtype=np.float64)
        self.atr = atr_series.to_numpy(dtype=np.float64)
        self.minute = (bars.index.hour * 60 + bars.index.minute).to_numpy()
        self.day = bars.index.normalize().to_numpy()
        self.n = len(bars)
        self.start_ns = bars.index.to_numpy().astype("datetime64[ns]").astype(np.int64)

    def flat_targets(self, flat_time):
        """
        For each bar: index of the bar where we must be flat that day, and whether we exit
        at its OPEN (normal day) or at its CLOSE (half day, no bar at flat_time).
        """
        flat_min = _hhmm_to_min(flat_time)
        flat_idx = np.full(self.n, -1, dtype=np.int64)
        at_open = np.zeros(self.n, dtype=bool)
        df = pd.DataFrame({"day": self.day, "minute": self.minute, "i": np.arange(self.n)})
        rth = df[(df["minute"] >= 9 * 60 + 30) & (df["minute"] < 16 * 60)]
        for day, g in rth.groupby("day"):
            at_flat = g[g["minute"] >= flat_min]
            if len(at_flat) > 0:
                target = int(at_flat["i"].iloc[0])
                use_open = True
            else:
                target = int(g["i"].iloc[-1])
                use_open = False
            same_day = df["day"] == day
            flat_idx[same_day.to_numpy()] = target
            at_open[same_day.to_numpy()] = use_open
        return flat_idx, at_open

    def entry_candidates(self, first_entry, last_entry):
        """Bars e where an entry is allowed: start in window and bar e-1 is the bar just before."""
        first_min = _hhmm_to_min(first_entry)
        last_min = _hhmm_to_min(last_entry)
        ok = (self.minute >= first_min) & (self.minute <= last_min)
        prev_gap = np.zeros(self.n, dtype=np.int64)
        prev_gap[1:] = self.start_ns[1:] - self.start_ns[:-1]
        five_min = 5 * 60 * 10**9
        ok = ok & (prev_gap == five_min)
        ok[0] = False
        atr_prev = np.full(self.n, np.nan)
        atr_prev[1:] = self.atr[:-1]
        ok = ok & np.isfinite(atr_prev) & (atr_prev > 0)
        return np.flatnonzero(ok)


def simulate_one(bd, e, direction, flat_idx, at_open, p, tick, commission_pts):
    """
    One trade. direction = +1 long, -1 short.
    Returns (exit_bar, entry_price, exit_price, R_points, pnl_points_after_costs, reason)
    """
    slip = p["slippage_ticks"] * tick
    a = bd.atr[e - 1]
    risk = p["stop_atr"] * a
    entry = bd.o[e] + direction * slip
    if direction == 1:
        stop = entry - risk
    else:
        stop = entry + risk
    extreme = entry
    trail_mult = p["trail_atr"]
    last = flat_idx[e]
    last_at_open = at_open[e]

    j = e
    exit_price = np.nan
    reason = ""
    while True:
        if j == last and last_at_open:
            exit_price = bd.o[j] - direction * slip
            reason = "flat"
            break
        if direction == 1:
            if bd.o[j] <= stop and j > e:
                exit_price = bd.o[j] - slip
                reason = "stop_gap"
                break
            if bd.l[j] <= stop:
                exit_price = stop - slip
                reason = "stop"
                break
        else:
            if bd.o[j] >= stop and j > e:
                exit_price = bd.o[j] + slip
                reason = "stop_gap"
                break
            if bd.h[j] >= stop:
                exit_price = stop + slip
                reason = "stop"
                break
        if j == last:
            # half day: no flat_time bar, leave at the close of the last regular bar
            exit_price = bd.c[j] - direction * slip
            reason = "flat"
            break
        # bar closed: update the trailing stop
        if trail_mult > 0:
            if direction == 1:
                if bd.h[j] > extreme:
                    extreme = bd.h[j]
                trail = extreme - trail_mult * bd.atr[j]
                if trail > stop:
                    stop = trail
            else:
                if bd.l[j] < extreme:
                    extreme = bd.l[j]
                trail = extreme + trail_mult * bd.atr[j]
                if trail < stop:
                    stop = trail
        j += 1

    pnl = direction * (exit_price - entry) - commission_pts
    return j, entry, exit_price, risk, pnl, reason


def outcome_table(bd, candidates, p, market):
    """Outcome of a long and a short trade from every candidate entry bar."""
    flat_idx, at_open = bd.flat_targets(p["flat_time"])
    tick = market["tick"]
    commission_pts = market["commission_rt"] / market["point_value"]
    rows = []
    for e in candidates:
        if flat_idx[e] < 0:
            continue
        if flat_idx[e] < e:
            continue
        for direction in (1, -1):
            j, entry, exit_price, risk, pnl, reason = simulate_one(
                bd, e, direction, flat_idx, at_open, p, tick, commission_pts)
            rows.append((e, direction, j, entry, exit_price, risk, pnl, pnl / risk, reason))
    table = pd.DataFrame(rows, columns=[
        "entry_bar", "direction", "exit_bar", "entry", "exit", "risk_pts", "pnl_pts", "R", "reason"])
    return table


def table_lookup(table):
    """Fast access: dict (entry_bar, direction) -> row index."""
    keys = list(zip(table["entry_bar"].to_numpy(), table["direction"].to_numpy()))
    return {k: i for i, k in enumerate(keys)}


def sequence_trades(signal_dir, candidates, table, lookup):
    """
    One position at a time.
    signal_dir[e] = +1 / -1 / 0 for each candidate entry bar e (array over all bars).
    A new entry needs e > exit bar of the previous trade.
    """
    taken = []
    busy_until = -1
    exit_bar = table["exit_bar"].to_numpy()
    for e in candidates:
        d = signal_dir[e]
        if d == 0:
            continue
        if e <= busy_until:
            continue
        key = (e, d)
        if key not in lookup:
            continue
        row = lookup[key]
        taken.append(row)
        busy_until = exit_bar[row]
    trades = table.iloc[taken].copy()
    return trades


def signal_directions(bars, ind, p, n):
    """
    Signal on bar e-1, stored at index e (the entry bar).
    """
    c = bars["close"]
    long_ok = (c > ind["ma"]) & ind["ma_up"] & (c > ind["hh"]) & (ind["er"] > p["er_min"]) & (c > ind["upper"])
    short_ok = (c < ind["ma"]) & ind["ma_down"] & (c < ind["ll"]) & (ind["er"] > p["er_min"]) & (c < ind["lower"])
    long_ok = long_ok.fillna(False).to_numpy(dtype=bool)
    short_ok = short_ok.fillna(False).to_numpy(dtype=bool)
    sig = np.zeros(n, dtype=np.int64)
    sig[1:][long_ok[:-1]] = 1
    sig[1:][short_ok[:-1]] = -1
    return sig
