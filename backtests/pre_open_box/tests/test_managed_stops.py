"""
Hand-made price paths to check the new stop rules (pre_open/execution/managed_stops.py).
Run:  python -m pytest tests   (or: python tests/test_managed_stops.py)

Every bar has open = high = low = close, so we control the path exactly.
Entry price = first price. Risk = 10 points, so 1R = 10 points.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pre_open.execution.managed_stops import (StopRule, simulate, previous_candle_extremes,
                                              REASON_STOP, REASON_MOVED_STOP, REASON_TARGET, REASON_TIME)

MINUTE = 60 * 1_000_000_000


def run(prices, direction, rule, risk=10.0, atr=5.0, flat_bar=10**9, slip=0.0, minutes_per_bar=1):
    p = np.array(prices, dtype=np.float64)
    ts = np.arange(len(p), dtype=np.int64) * MINUTE * minutes_per_bar
    bars = (p.copy(), p.copy(), p.copy(), p.copy(), ts)
    profit, exit_bar, reason, mfe = simulate(rule, bars, {}, np.array([0]), np.array([flat_bar]),
                                             np.array([len(p) - 1]), np.array([direction]), np.array([p[0]]),
                                             np.array([risk]), np.array([atr]), slip)
    return profit[0], int(exit_bar[0]), int(reason[0])


def test_fixed_stop_short():
    # short at 100, stop 110: price goes up to 110
    profit, bar, reason = run([100, 104, 108, 110, 90], -1, StopRule("fixed", tp_r=3.0))
    assert profit == -10.0 and bar == 3 and reason == REASON_STOP


def test_fixed_target_short():
    profit, bar, reason = run([100, 90, 80, 70, 60], -1, StopRule("fixed", tp_r=3.0))
    assert profit == 30.0 and bar == 3 and reason == REASON_TARGET


def test_step_1r_short():
    # +1R at 90 -> stop 100 (breakeven); +2R at 80 -> stop 90 (+1R); back to 89 -> not hit; 90 -> hit
    profit, bar, reason = run([100, 95, 90, 85, 80, 85, 89, 90, 70], -1, StopRule("step", tp_r=0.0, step_r=1.0, lag=1))
    assert profit == 10.0 and bar == 7 and reason == REASON_MOVED_STOP


def test_step_1r_back_to_breakeven_long():
    # long at 100: +1R at 110 -> stop 100; falls back to 100 -> out at 0
    profit, bar, reason = run([100, 105, 110, 104, 100, 120], 1, StopRule("step", tp_r=0.0, step_r=1.0, lag=1))
    assert profit == 0.0 and bar == 4 and reason == REASON_MOVED_STOP


def test_step_lag_2():
    # lag 2: at +1R nothing moves, so a return to 101 does not stop us; at +2R stop -> 0
    profit, bar, reason = run([100, 110, 101, 120, 105, 100], 1, StopRule("step", tp_r=0.0, step_r=1.0, lag=2))
    assert profit == 0.0 and bar == 5 and reason == REASON_MOVED_STOP


def test_breakeven_lock():
    # breakeven at +1R with lock +0.2R: stop goes to 102 (long)
    profit, bar, reason = run([100, 110, 103, 102, 120], 1, StopRule("breakeven", tp_r=0.0, trigger_r=1.0, lock_r=0.2))
    assert abs(profit - 2.0) < 1e-9 and bar == 3 and reason == REASON_MOVED_STOP


def test_trail_r_starts_after_trigger():
    # trail 1R after +2R (short): best 75 (+2.5R) -> stop 85 (+1.5R)
    profit, bar, reason = run([100, 88, 75, 80, 84, 85, 50], -1, StopRule("trail_r", tp_r=0.0, trigger_r=2.0, distance_r=1.0))
    assert profit == 15.0 and bar == 5 and reason == REASON_MOVED_STOP


def test_trail_r_not_active_before_trigger():
    # trigger +2R never reached: best +1.5R, then back to the initial stop
    profit, bar, reason = run([100, 115, 105, 90], 1, StopRule("trail_r", tp_r=0.0, trigger_r=2.0, distance_r=1.0))
    assert profit == -10.0 and bar == 3 and reason == REASON_STOP


def test_trail_atr():
    # ATR 4, mult 2 -> distance 8 points, from the start (trigger 0), long
    profit, bar, reason = run([100, 106, 112, 104, 120], 1, StopRule("trail_pts", tp_r=0.0, trigger_r=0.0, atr_mult=2.0), atr=4.0)
    assert profit == 4.0 and bar == 3 and reason == REASON_MOVED_STOP


def test_candle_extremes_no_lookahead():
    # 1 bar per minute, 2-min candles: bars 0-1 candle A, 2-3 candle B, 4-5 candle C
    p = np.array([10.0, 12.0, 9.0, 8.0, 7.0, 11.0])
    ts = np.arange(6, dtype=np.int64) * MINUTE
    hi, lo = previous_candle_extremes(ts, p, p, 2)
    assert np.isnan(hi[0]) and np.isnan(hi[1])
    assert hi[2] == 12.0 and hi[3] == 12.0 and lo[2] == 10.0
    assert hi[4] == 9.0 and lo[5] == 8.0


def test_candle_trail_short():
    # 1-min candles = 1 bar each. Short at 100, risk 10, trigger +1R.
    # Bar 2 (90) reaches +1R: from bar 3 the stop = high of the previous candle + 1 tick.
    # Bar 3 uses candle of bar 2 (90) -> stop 90.25; bar 3 = 86 fine; bar 4 uses 86 -> 86.25.
    # Bar 4 opens at 87, above the stop: it fills at the open (87), so +13 points.
    profit, bar, reason = run([100, 95, 90, 86, 87, 60], -1, StopRule("candle", tp_r=0.0, trigger_r=1.0, candle_min=1))
    assert abs(profit - 13.0) < 1e-9 and bar == 4 and reason == REASON_MOVED_STOP


def test_time_exit_wins():
    profit, bar, reason = run([100, 95, 92, 91, 60], -1, StopRule("step", tp_r=0.0, step_r=1.0), flat_bar=3, slip=0.25)
    assert profit == 100 - 91 - 0.25 and bar == 3 and reason == REASON_TIME


def test_gap_through_moved_stop():
    # long, stop at breakeven 100 after +1R; next bar opens at 95 -> fill at 95 (worse)
    profit, bar, reason = run([100, 110, 95, 120], 1, StopRule("breakeven", tp_r=0.0, trigger_r=1.0))
    assert profit == -5.0 and bar == 2 and reason == REASON_MOVED_STOP


if __name__ == "__main__":
    n = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            n += 1
    print(str(n) + " tests passed")
