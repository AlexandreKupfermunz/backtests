"""
Hand-made paths for staged stops (pre_open/execution/staged_stops.py).
Run:  python tests/test_staged_stops.py
Entry = first price, risk = 10 points (1R = 10).
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pre_open.execution.staged_stops import simulate_staged, stages, ladder


def run(prices, direction, tp_r, pairs=None, trig_lock=None, flat=10**9, slip=0.0):
    p = np.array(prices, dtype=np.float64)
    if trig_lock is None:
        trig, lock = stages(pairs or [])
    else:
        trig, lock = trig_lock
    out = simulate_staged(p, p.copy(), p.copy(), p.copy(), np.array([0]), np.array([flat]), np.array([len(p) - 1]),
                          np.array([direction]), np.array([p[0]]), np.array([10.0]), float(tp_r), trig, lock, slip)
    return [x[0] for x in out]


def test_lock_1r_after_2r_short():
    # your idea: at +2R (price 80) the stop goes to +1R (price 90). Back to 90 -> +10
    profit, bar, reason, best, worst = run([100, 92, 85, 80, 84, 90, 60], -1, 3.0, [(2.0, 1.0)])
    assert profit == 10.0 and bar == 5 and reason == 2


def test_lock_not_reached_keeps_first_stop():
    # +1.5R only, then back to the first stop
    profit, bar, reason, best, worst = run([100, 85, 95, 110], -1, 3.0, [(2.0, 1.0)])
    assert profit == -10.0 and bar == 3 and reason == 1


def test_two_stages_long():
    # (1, 0) then (2, 1): reaches +2R, comes back to +1R
    profit, bar, reason, best, worst = run([100, 110, 120, 115, 110, 90], 1, 0.0, [(1.0, 0.0), (2.0, 1.0)])
    assert profit == 10.0 and bar == 4 and reason == 2


def test_ladder_matches_step():
    # ladder(1, 1, 1) = step every 1R, 1 behind: +3R then back to +2R
    profit, bar, reason, best, worst = run([100, 110, 120, 130, 125, 120, 200], 1, 0.0, trig_lock=ladder(1.0, 1.0, 1.0))
    assert profit == 20.0 and bar == 5


def test_worst_point_before_exit():
    # goes -0.8R first, then target 1R
    profit, bar, reason, best, worst = run([100, 92, 105, 110], 1, 1.0, [])
    assert profit == 10.0 and worst == -8.0 and reason == 3


def test_target_before_lock():
    profit, bar, reason, best, worst = run([100, 90, 80, 70], -1, 2.0, [(2.0, 1.0)])
    assert profit == 20.0 and bar == 2 and reason == 3


if __name__ == "__main__":
    n = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            n += 1
    print(str(n) + " tests passed")
