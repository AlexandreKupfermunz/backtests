"""
Trade simulator on the 4-tick range bars.

Rules (conservative):
- Entry at the open of the entry bar (slippage already in entry_fill).
- On each bar, first check the TIME exit, then the STOP, then the TARGET.
  If stop and target are both touched in the same bar, we assume the stop
  was hit first. With 1-point bars this almost never happens.
- If a bar opens beyond the stop (gap), we fill at the open (worse price).
- Stop and time exits pay slippage. Target exits are limit orders: no slippage.
- The trailing stop is updated AFTER the bar is checked, so a new stop level
  is only used from the next bar. No intrabar guessing.

Prices inside the loop are handled as "profit in points" for the trade
direction, so the same code works for longs and shorts.
"""
import math

import numpy as np
from numba import njit, prange

from pre_open.execution.exits import TRAIL_CODES

REASON_STOP = 1
REASON_MOVED_STOP = 2
REASON_TARGET = 3
REASON_TIME = 4
REASON_END_OF_DAY = 5
REASON_NAMES = {0: "invalid", 1: "stop", 2: "moved_stop", 3: "target", 4: "time", 5: "end_of_day"}


@njit(cache=True)
def _simulate_one(open_, high, low, close, start, flat_bar, last_bar, direction, entry,
                  risk, tp_r, trail_type, trigger_r, distance_r, slip):
    stop = -risk            # stop level as a profit in points
    moved = False
    best = 0.0              # best profit seen so far (MFE)
    i = start
    while i <= last_bar:
        if i >= flat_bar:
            if direction > 0:
                profit_at_open = open_[i] - entry
            else:
                profit_at_open = entry - open_[i]
            return profit_at_open - slip, i, REASON_TIME

        if direction > 0:
            worst_bar = low[i] - entry
            best_bar = high[i] - entry
            open_bar = open_[i] - entry
        else:
            worst_bar = entry - high[i]
            best_bar = entry - low[i]
            open_bar = entry - open_[i]

        if worst_bar <= stop:
            fill = stop
            if open_bar < stop:
                fill = open_bar
            if moved:
                return fill - slip, i, REASON_MOVED_STOP
            else:
                return fill - slip, i, REASON_STOP

        if tp_r > 0.0:
            target = tp_r * risk
            if best_bar >= target:
                return target, i, REASON_TARGET

        if best_bar > best:
            best = best_bar

        new_stop = stop
        if trail_type == 1:
            if best >= trigger_r * risk:
                new_stop = 0.0
        elif trail_type == 2:
            if best >= trigger_r * risk:
                new_stop = best - distance_r * risk
        elif trail_type == 3:
            step = trigger_r * risk
            steps = math.floor(best / step)
            if steps >= 1:
                new_stop = (steps - 1) * step
        if new_stop > stop:
            stop = new_stop
            moved = True
        i += 1

    if direction > 0:
        final = close[last_bar] - entry
    else:
        final = entry - close[last_bar]
    return final - slip, last_bar, REASON_END_OF_DAY


@njit(parallel=True, cache=True)
def simulate_trades(open_, high, low, close, entry_bar, flat_bar, last_bar, direction, entry_fill,
                    risk, tp_r, trail_type, trigger_r, distance_r, slip):
    n = entry_bar.shape[0]
    profit = np.full(n, np.nan)
    exit_bar = np.full(n, -1, dtype=np.int64)
    reason = np.zeros(n, dtype=np.int8)
    for k in prange(n):
        if entry_bar[k] < 0:
            continue
        if not (risk[k] > 0.0):
            continue
        p, e, r = _simulate_one(open_, high, low, close, entry_bar[k], flat_bar[k], last_bar[k],
                                direction[k], entry_fill[k], risk[k], tp_r, trail_type,
                                trigger_r, distance_r, slip)
        profit[k] = p
        exit_bar[k] = e
        reason[k] = r
    return profit, exit_bar, reason


def compute_risk(cfg, direction, entry_fill, extra):
    """Initial risk in points for each candidate, using the ACTUAL signal direction."""
    if cfg.stop_type == "box":
        long_risk = entry_fill - extra["box_low"].values
        short_risk = extra["box_high"].values - entry_fill
        risk = np.where(direction > 0, long_risk, short_risk)
    elif cfg.stop_type == "box_mid":
        risk = direction * (entry_fill - extra["box_mid"].values)
    elif cfg.stop_type == "points":
        risk = np.full(len(direction), cfg.stop_value)
    elif cfg.stop_type == "atr":
        risk = cfg.stop_value * extra["atr5"].values
    else:
        raise ValueError("Unknown stop type: " + cfg.stop_type)
    risk = np.asarray(risk, dtype=np.float64)
    risk[~(risk > 0)] = np.nan
    return risk


def run_exit(cfg, bars_arrays, entry_bar, flat_bar, last_bar, direction, entry_fill, risk, slip):
    open_, high, low, close = bars_arrays
    return simulate_trades(open_, high, low, close,
                           entry_bar.astype(np.int64), flat_bar.astype(np.int64), last_bar.astype(np.int64),
                           direction.astype(np.int64), entry_fill.astype(np.float64), risk.astype(np.float64),
                           float(cfg.tp_r), TRAIL_CODES[cfg.trail_type], float(cfg.trail_trigger_r),
                           float(cfg.trail_distance_r), float(slip))
