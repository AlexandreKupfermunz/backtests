"""
Entry with a LIMIT order after the breakout signal, then the same exit as the bot
(fixed stop at the other side of the box, target in R, time exit).

Fill rules (conservative, because a limit order waits in a queue):
- The order is placed when the breakout candle closes. It works from the next range bar.
- It fills only if price trades AT LEAST 1 TICK THROUGH the limit
  (sell limit: bar high >= limit + 1 tick; buy limit: bar low <= limit - 1 tick).
  Just touching the limit is NOT a fill.
- Fill price = the limit price (even if the bar opened beyond it). No entry slippage.
- On the fill bar the stop is checked (if the bar also reaches the stop, we are stopped),
  but the target is NOT allowed on the fill bar.
- If the order is not filled by the cancel bar (or the time exit), the trade is missed.
- After the fill: same engine as managed_stops.py (time exit, then stop, then target;
  stop and time exits pay slippage, targets do not).
Risk (R) of a filled trade = distance from the limit price to the stop.
"""
import numpy as np
from numba import njit, prange

from pre_open.execution.managed_stops import _simulate_one, KIND_FIXED

REASON_MISSED = 0
REASON_STOP_ON_FILL_BAR = 6


@njit(cache=True)
def _limit_one(open_, high, low, close, start, cancel_bar, flat_bar, last_bar, direction, limit, stop_price,
               tp_r, slip, tick):
    """Returns (profit points, exit bar, reason, fill bar, risk points). profit = NaN when missed."""
    dummy = np.empty(1)
    i = start
    fill_bar = -1
    while i <= last_bar and i <= cancel_bar and i < flat_bar:
        if direction < 0:
            if high[i] >= limit + tick:
                fill_bar = i
                break
        else:
            if low[i] <= limit - tick:
                fill_bar = i
                break
        i += 1
    if fill_bar < 0:
        return np.nan, -1, REASON_MISSED, -1, np.nan
    if direction < 0:
        risk = stop_price - limit
    else:
        risk = limit - stop_price
    if not (risk > 0.0):
        return np.nan, -1, REASON_MISSED, -1, np.nan
    # stop on the fill bar (conservative)
    if direction < 0:
        if high[fill_bar] >= stop_price:
            return -risk - slip, fill_bar, REASON_STOP_ON_FILL_BAR, fill_bar, risk
    else:
        if low[fill_bar] <= stop_price:
            return -risk - slip, fill_bar, REASON_STOP_ON_FILL_BAR, fill_bar, risk
    nxt = fill_bar + 1
    if nxt > last_bar:
        if direction > 0:
            final = close[last_bar] - limit
        else:
            final = limit - close[last_bar]
        return final - slip, last_bar, 5, fill_bar, risk
    p, e, r, b = _simulate_one(open_, high, low, close, dummy, dummy, nxt, flat_bar, last_bar, direction,
                               limit, risk, tp_r, KIND_FIXED, 0.0, 1.0, 1, 0.0, 0.0, 0.0, slip)
    return p, e, r, fill_bar, risk


@njit(parallel=True, cache=True)
def simulate_limit(open_, high, low, close, start, cancel_bar, flat_bar, last_bar, direction, limit, stop_price,
                   tp_r, slip, tick):
    n = start.shape[0]
    profit = np.full(n, np.nan)
    exit_bar = np.full(n, -1, dtype=np.int64)
    reason = np.zeros(n, dtype=np.int8)
    fill_bar = np.full(n, -1, dtype=np.int64)
    risk = np.full(n, np.nan)
    for k in prange(n):
        if start[k] < 0:
            continue
        p, e, r, f, rk = _limit_one(open_, high, low, close, start[k], cancel_bar[k], flat_bar[k], last_bar[k],
                                    direction[k], limit[k], stop_price[k], tp_r, slip, tick)
        profit[k] = p
        exit_bar[k] = e
        reason[k] = r
        fill_bar[k] = f
        risk[k] = rk
    return profit, exit_bar, reason, fill_bar, risk


def round_to_tick(price, tick=0.25):
    return np.round(np.asarray(price) / tick) * tick
