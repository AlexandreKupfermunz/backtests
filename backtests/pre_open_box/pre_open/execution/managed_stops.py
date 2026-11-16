"""
Stop management for the final rules: how the stop moves after the entry.

Same trade engine rules as simulator.py (conservative):
- On each bar: first the TIME exit, then the STOP, then the TARGET.
  If stop and target are touched in the same bar, the stop wins.
- A bar that opens beyond the stop fills at the open (worse price).
- Stop and time exits pay slippage. Target exits are limit orders: no slippage.
- A moved stop is only used from the NEXT bar. No intrabar guessing.

Profit is handled in points "for the trade direction" (positive = good),
so the same code works for longs and shorts. R = initial risk in points.

Stop kinds (STOP_KINDS):
    fixed      the stop never moves (the current bot)
    breakeven  at +trigger R, the stop goes to entry + lock R
    step       every +step R reached, the stop jumps one step.
               lag 1: at +1R stop = 0R, at +2R stop = +1R, at +3R stop = +2R ...
               lag 2: at +2R stop = 0R, at +3R stop = +1R ...
    trail_r    after +trigger R, the stop follows the best price at distance R
    trail_pts  same, but the distance is in points (k x ATR, fixed at the signal)
    candle     after +trigger R, the stop goes 1 tick beyond the extreme of the
               last COMPLETED candle (short: last candle high, long: last candle low)
In every kind the stop only moves in the trade's favour, never back.
"""
from dataclasses import dataclass

import math

import numpy as np
from numba import njit, prange

KIND_FIXED = 0
KIND_BREAKEVEN = 1
KIND_STEP = 2
KIND_TRAIL_R = 3
KIND_TRAIL_PTS = 4
KIND_CANDLE = 5
STOP_KINDS = {"fixed": KIND_FIXED, "breakeven": KIND_BREAKEVEN, "step": KIND_STEP,
              "trail_r": KIND_TRAIL_R, "trail_pts": KIND_TRAIL_PTS, "candle": KIND_CANDLE}

REASON_STOP = 1
REASON_MOVED_STOP = 2
REASON_TARGET = 3
REASON_TIME = 4
REASON_END_OF_DAY = 5
REASON_NAMES = {0: "invalid", 1: "stop", 2: "moved_stop", 3: "target", 4: "time", 5: "end_of_day"}


@dataclass(frozen=True)
class StopRule:
    kind: str
    tp_r: float = 0.0          # 0 = no target
    trigger_r: float = 0.0     # profit (R) before the stop starts to move
    step_r: float = 1.0        # step size (step kind)
    lag: int = 1               # steps the stop stays behind (step kind)
    distance_r: float = 1.0    # trail distance (trail_r kind)
    atr_mult: float = 2.0      # trail distance = atr_mult x ATR (trail_pts kind)
    lock_r: float = 0.0        # breakeven kind: stop goes to entry + lock_r
    candle_min: int = 5        # candle kind: candle size in minutes

    @property
    def stop_label(self):
        if self.kind == "fixed":
            return "fixed stop"
        elif self.kind == "breakeven":
            text = "breakeven at +" + _num(self.trigger_r) + "R"
            if self.lock_r > 0:
                text = text + " (lock +" + _num(self.lock_r) + "R)"
            return text
        elif self.kind == "step":
            text = "step every " + _num(self.step_r) + "R"
            if self.lag > 1:
                text = text + ", " + str(self.lag) + " steps behind"
            return text
        elif self.kind == "trail_r":
            return "trail " + _num(self.distance_r) + "R after +" + _num(self.trigger_r) + "R"
        elif self.kind == "trail_pts":
            return "trail " + _num(self.atr_mult) + " ATR after +" + _num(self.trigger_r) + "R"
        else:
            return str(self.candle_min) + "-min candle trail after +" + _num(self.trigger_r) + "R"

    @property
    def tp_label(self):
        if self.tp_r > 0:
            return "target " + _num(self.tp_r) + "R"
        else:
            return "no target"

    @property
    def name(self):
        return self.stop_label + " | " + self.tp_label

    def first_move_r(self):
        """Profit (R) where the stop can first move. None = never moves."""
        if self.kind == "fixed":
            return None
        elif self.kind == "step":
            return self.step_r * self.lag
        else:
            return self.trigger_r


def _num(x):
    if float(x).is_integer():
        return str(int(x))
    else:
        return str(x)


@njit(cache=True)
def _simulate_one(open_, high, low, close, cand_hi, cand_lo, start, flat_bar, last_bar, direction,
                  entry, risk, tp_r, kind, trigger_r, step_r, lag, distance_pts, lock_r, buffer_pts, slip):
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
            return profit_at_open - slip, i, REASON_TIME, best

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
                return fill - slip, i, REASON_MOVED_STOP, best
            else:
                return fill - slip, i, REASON_STOP, best

        if tp_r > 0.0:
            target = tp_r * risk
            if best_bar >= target:
                return target, i, REASON_TARGET, max(best, best_bar)

        if best_bar > best:
            best = best_bar

        new_stop = stop
        if kind == KIND_BREAKEVEN:
            if best >= trigger_r * risk:
                new_stop = lock_r * risk
        elif kind == KIND_STEP:
            step = step_r * risk
            steps = math.floor(best / step)
            if steps >= lag:
                new_stop = (steps - lag) * step
        elif kind == KIND_TRAIL_R:
            if best >= trigger_r * risk:
                new_stop = best - distance_pts
        elif kind == KIND_TRAIL_PTS:
            if best >= trigger_r * risk:
                new_stop = best - distance_pts
        elif kind == KIND_CANDLE:
            if best >= trigger_r * risk and i + 1 <= last_bar:
                if direction > 0:
                    level = cand_lo[i + 1] - buffer_pts
                    candle_stop = level - entry
                else:
                    level = cand_hi[i + 1] + buffer_pts
                    candle_stop = entry - level
                if not math.isnan(candle_stop):
                    new_stop = candle_stop
        if new_stop > stop:
            stop = new_stop
            moved = True
        i += 1

    if direction > 0:
        final = close[last_bar] - entry
    else:
        final = entry - close[last_bar]
    return final - slip, last_bar, REASON_END_OF_DAY, best


@njit(parallel=True, cache=True)
def _simulate_all(open_, high, low, close, cand_hi, cand_lo, entry_bar, flat_bar, last_bar, direction,
                  entry_fill, risk, distance_pts, tp_r, kind, trigger_r, step_r, lag, lock_r, buffer_pts, slip):
    n = entry_bar.shape[0]
    profit = np.full(n, np.nan)
    exit_bar = np.full(n, -1, dtype=np.int64)
    reason = np.zeros(n, dtype=np.int8)
    mfe = np.full(n, np.nan)
    for k in prange(n):
        if entry_bar[k] < 0:
            continue
        if not (risk[k] > 0.0):
            continue
        p, e, r, b = _simulate_one(open_, high, low, close, cand_hi, cand_lo, entry_bar[k], flat_bar[k],
                                   last_bar[k], direction[k], entry_fill[k], risk[k], tp_r, kind, trigger_r,
                                   step_r, lag, distance_pts[k], lock_r, buffer_pts, slip)
        profit[k] = p
        exit_bar[k] = e
        reason[k] = r
        mfe[k] = b
    return profit, exit_bar, reason, mfe


def previous_candle_extremes(ts_ns, high, low, minutes):
    """
    For every bar: high and low of the last COMPLETED clock candle of `minutes`
    before the candle this bar belongs to. A range bar belongs to the candle
    where it starts. NaN for the first candle of the file.
    Only uses bars of earlier candles, so there is no look-ahead.
    """
    width = np.int64(minutes) * 60 * 1_000_000_000
    bucket = ts_ns // width
    change = np.nonzero(np.diff(bucket))[0] + 1
    starts = np.concatenate([[0], change])
    ends = np.concatenate([change, [len(bucket)]])
    group_hi = np.maximum.reduceat(high, starts)
    group_lo = np.minimum.reduceat(low, starts)
    prev_hi = np.full(len(starts), np.nan)
    prev_lo = np.full(len(starts), np.nan)
    prev_hi[1:] = group_hi[:-1]
    prev_lo[1:] = group_lo[:-1]
    sizes = ends - starts
    return np.repeat(prev_hi, sizes), np.repeat(prev_lo, sizes)


def simulate(rule, bars, candle_cache, entry_bar, flat_bar, last_bar, direction, entry_fill, risk, atr, slip,
             tick_size=0.25):
    """
    Run one StopRule on all candidate trades.
    bars = (open, high, low, close, ts_ns) numpy arrays.
    candle_cache = dict {minutes: (prev_hi, prev_lo)}; filled on demand.
    Returns profit (points, after slippage, before commission), exit bar, exit reason, MFE (points).
    """
    open_, high, low, close, ts_ns = bars
    if rule.kind == "candle":
        if rule.candle_min not in candle_cache:
            candle_cache[rule.candle_min] = previous_candle_extremes(ts_ns, high, low, rule.candle_min)
        cand_hi, cand_lo = candle_cache[rule.candle_min]
    else:
        cand_hi = np.empty(1)
        cand_lo = np.empty(1)
    if rule.kind == "trail_r":
        distance = rule.distance_r * risk
    elif rule.kind == "trail_pts":
        distance = rule.atr_mult * atr
    else:
        distance = np.zeros(len(risk))
    distance = np.asarray(distance, dtype=np.float64)
    return _simulate_all(open_, high, low, close, cand_hi, cand_lo,
                         np.asarray(entry_bar, dtype=np.int64), np.asarray(flat_bar, dtype=np.int64),
                         np.asarray(last_bar, dtype=np.int64), np.asarray(direction, dtype=np.int64),
                         np.asarray(entry_fill, dtype=np.float64), np.asarray(risk, dtype=np.float64), distance,
                         float(rule.tp_r), STOP_KINDS[rule.kind], float(rule.trigger_r), float(rule.step_r),
                         int(rule.lag), float(rule.lock_r), float(tick_size), float(slip))
