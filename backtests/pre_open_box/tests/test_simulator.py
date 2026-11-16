"""
Small hand-made price paths to check the exit logic.
Run:  python -m pytest tests   (or: python tests/test_simulator.py)
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pre_open.execution.simulator import simulate_trades, REASON_STOP, REASON_MOVED_STOP, REASON_TARGET, REASON_TIME
from pre_open.execution.exits import TRAIL_CODES


def make_path(prices):
    """Each price becomes a bar with high = low = open = close (exact control)."""
    p = np.array(prices, dtype=np.float64)
    return p.copy(), p.copy(), p.copy(), p.copy()


def run(prices, direction, risk, tp_r, trail, trigger=0.0, distance=0.0, flat_bar=10**9, slip=0.0):
    o, h, l, c = make_path(prices)
    profit, exit_bar, reason = simulate_trades(
        o, h, l, c,
        np.array([0]), np.array([flat_bar]), np.array([len(prices) - 1]),
        np.array([direction]), np.array([prices[0]]), np.array([risk]),
        tp_r, TRAIL_CODES[trail], trigger, distance, slip)
    return profit[0], exit_bar[0], reason[0]


def test_fixed_stop_long():
    p, bar, why = run([100, 95, 89, 80], 1, 10.0, 3.0, "none")
    assert why == REASON_STOP and bar == 2
    # bar 2 opens at 89, below the stop at 90: gap fill at the open
    assert p == -11.0


def test_target_short():
    p, bar, why = run([100, 95, 85, 69, 60], -1, 10.0, 3.0, "none")
    assert why == REASON_TARGET and bar == 3 and p == 30.0


def test_breakeven():
    p, bar, why = run([100, 111, 105, 99], 1, 10.0, 3.0, "breakeven", trigger=1.0)
    assert why == REASON_MOVED_STOP and bar == 3 and p == -1.0  # gap below 0 -> fill at open 99


def test_step_trail():
    # +2.5R reached -> step 1R stop at +1R (110). Price falls to 110.
    p, bar, why = run([100, 110, 125, 118, 110, 100], 1, 10.0, 0.0, "step", trigger=1.0)
    assert why == REASON_MOVED_STOP and bar == 4 and p == 10.0


def test_trailing_stop_short():
    # short, trail 1R from start: best profit 30 at price 70 -> stop at profit 20 (price 80)
    p, bar, why = run([100, 90, 70, 75, 80, 90], -1, 10.0, 0.0, "trail", trigger=0.0, distance=1.0)
    assert why == REASON_MOVED_STOP and bar == 4 and p == 20.0


def test_stop_moves_only_after_bar():
    # The new stop from bar 1 must not be used inside bar 1 itself.
    o = np.array([100.0, 100.0, 112.0])
    h = np.array([100.0, 125.0, 112.0])
    l = np.array([100.0, 105.0, 112.0])
    c = np.array([100.0, 106.0, 112.0])
    profit, exit_bar, reason = simulate_trades(
        o, h, l, c, np.array([0]), np.array([10**9]), np.array([2]), np.array([1]),
        np.array([100.0]), np.array([10.0]), 0.0, TRAIL_CODES["step"], 1.0, 0.0, 0.0)
    assert reason[0] != REASON_MOVED_STOP or exit_bar[0] == 2


def test_time_exit_with_slippage():
    p, bar, why = run([100, 101, 102, 103], 1, 10.0, 3.0, "none", flat_bar=2, slip=0.25)
    assert why == REASON_TIME and bar == 2 and p == 1.75


def test_stop_before_target_same_bar():
    o = np.array([100.0, 100.0])
    h = np.array([100.0, 131.0])
    l = np.array([100.0, 89.0])
    c = np.array([100.0, 120.0])
    profit, exit_bar, reason = simulate_trades(
        o, h, l, c, np.array([0]), np.array([10**9]), np.array([1]), np.array([1]),
        np.array([100.0]), np.array([10.0]), 3.0, 0, 0.0, 0.0, 0.0)
    assert reason[0] == REASON_STOP


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
