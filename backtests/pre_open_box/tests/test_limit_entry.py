"""
Hand-made paths for the limit entry (pre_open/execution/limit_entry.py).
Run:  python tests/test_limit_entry.py   (or python -m pytest tests)
Every bar has open = high = low = close unless said otherwise.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pre_open.execution.limit_entry import simulate_limit, REASON_MISSED, REASON_STOP_ON_FILL_BAR

TICK = 0.25


def run(prices, direction, limit, stop, tp_r, cancel=10**9, flat=10**9, slip=0.0, highs=None, lows=None):
    p = np.array(prices, dtype=np.float64)
    h = p.copy() if highs is None else np.array(highs, dtype=np.float64)
    l = p.copy() if lows is None else np.array(lows, dtype=np.float64)
    out = simulate_limit(p.copy(), h, l, p.copy(), np.array([0]), np.array([cancel]), np.array([flat]),
                         np.array([len(p) - 1]), np.array([direction]), np.array([float(limit)]),
                         np.array([float(stop)]), float(tp_r), slip, TICK)
    return [x[0] for x in out]


def test_short_fill_needs_trade_through():
    # sell limit 100, stop 110 -> risk 10. Price touches 100 exactly: no fill. Then 100.25: fill.
    profit, exit_bar, reason, fill, risk = run([98, 100, 99, 100.25, 95, 90, 80, 70], -1, 100, 110, 3.0)
    assert fill == 3 and risk == 10.0
    assert profit == 30.0 and exit_bar == 7 and reason == 3


def test_short_touch_only_is_missed():
    profit, exit_bar, reason, fill, risk = run([98, 100, 99, 95, 90], -1, 100, 110, 3.0)
    assert np.isnan(profit) and reason == REASON_MISSED and fill == -1


def test_long_fill_and_stop():
    # buy limit 100, stop 95 -> risk 5. Fill at 99.75, then down to 95 -> -5
    profit, exit_bar, reason, fill, risk = run([102, 101, 99.75, 97, 95, 120], 1, 100, 95, 3.0)
    assert fill == 2 and profit == -5.0 and exit_bar == 4 and reason == 1


def test_cancel_time():
    # the pullback comes after the cancel bar: missed
    profit, exit_bar, reason, fill, risk = run([98, 97, 96, 101, 90], -1, 100, 110, 3.0, cancel=2)
    assert np.isnan(profit) and reason == REASON_MISSED


def test_stop_on_fill_bar():
    # one wide bar goes through the limit AND the stop: stopped, with slippage
    profit, exit_bar, reason, fill, risk = run([98, 105, 90], -1, 100, 110, 3.0, slip=0.25,
                                               highs=[98, 111, 90], lows=[98, 99, 90])
    assert fill == 1 and reason == REASON_STOP_ON_FILL_BAR and profit == -10.25


def test_no_target_on_fill_bar():
    # the fill bar reaches the target price too: not counted, the target is hit on a later bar
    profit, exit_bar, reason, fill, risk = run([98, 99, 69, 70], -1, 100, 110, 3.0,
                                               highs=[98, 100.5, 69, 70], lows=[98, 69, 69, 70])
    assert fill == 1 and exit_bar == 2 and profit == 30.0


def test_time_exit_after_fill():
    profit, exit_bar, reason, fill, risk = run([98, 100.5, 97, 96, 50], -1, 100, 110, 3.0, flat=3, slip=0.25)
    assert fill == 1 and exit_bar == 3 and reason == 4 and profit == 100 - 96 - 0.25


if __name__ == "__main__":
    n = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            n += 1
    print(str(n) + " tests passed")
